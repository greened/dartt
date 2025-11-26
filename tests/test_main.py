#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

from dataclasses import dataclass
import itertools
import logging
from pathlib import Path
import  tomllib
import pyfakefs
import pytest
import pyudev
import shutil
import sys
from tempfile import TemporaryDirectory
from typing import Callable, Dict, Iterable, Sequence
import unittest
from unittest.mock import MagicMock

import dartt.archiver as archiver
import dartt.audiocd as audiocd
import dartt.collection as collection
import dartt.config as config
import dartt.disc as disc
from dartt.main import main
from dartt.makemkvcon import MakeMKVCon
import dartt.musicbrainz as mb
import dartt.ripper as ripper
import dartt.tagger as tagger
import dartt.transcoder as transcoder

from . import common


@pytest.fixture
def PatchedDefaultMainCommand(
        PatchedCommandFactory,
) -> None:
    """Patch sh.Command for main tests using defaults.

    :param PatchedCommandFactory: Patcher.
    :returns: Patches sh.Command for main tests.

    """
    PatchedCommandFactory(
        {
            'eject': '',
            'pass': 'password',
        }
    )


@pytest.fixture
def MockMultiprocessingPool(mocker) -> None:
    """Patch multiprocessing.Pool to execute functions single-threaded.
    pyfakefs does not work with multiprocessing.

    :param mocker: A pytest-mock mocker.
    :returns: Patches multiprocessing.Pool to simply run the provided function.

    """
    MockPoolClass = mocker.patch('dartt.main.Pool')
    MockPool = MockPoolClass.return_value.__enter__.return_value

    def mockApplyAsync(Func, Args, error_callback):
        Result = MagicMock()
        Result.get.return_value = Func(*Args)
        return Result

    MockPool.apply_async.side_effect = mockApplyAsync


def test_main_no_args(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        DefaultCD,
        PatchedDefaultDiscID,
        PatchedDefaultPyUdev,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    with monkeypatch.context() as M:
        DiscIDDict = mb.discIDToDict(DefaultDiscID)

        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        CDTracks =  DefaultCD.getTrackInfo()

        main()

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

        # Convert mock DiscID to real DscID.
        print(f'DiscIDDict: {DiscIDDict}')
        ExpectedDiscID = mb.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = DefaultCD.getDiscIDPath(DefaultConfig)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = mb.getDiscIDFromDict(ReadDiscIDDict)
        assert mb.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

        Archiver = archiver.CDParanoiaArchiver(DefaultConfig)
        ArchiveTranscoder = transcoder.FlacTranscoder(
            DefaultConfig, '/usr/bin/flac'
        )
        Transcoder = transcoder.FlacTranscoder(DefaultConfig, '/usr/bin/flac')
        Tagger = tagger.MetaFlacTagger(DefaultConfig)

        ExpectedDiscInfo = DefaultCD.getDiscInfo()

        DiscInfoPath = DefaultCD.getDiscInfoPath(DefaultConfig)
        assert DiscInfoPath.exists()
        with open(DiscInfoPath, 'rb') as InFile:
            ReadDiscInfoDict = tomllib.load(InFile)

        ReadDiscInfo = mb.getDiscInfoFromDict(DefaultConfig, ReadDiscInfoDict)
        assert ReadDiscInfo == ExpectedDiscInfo

        for Track in AudioTracks:
            TagPath = Tagger.getTagPath(Track)
            ExpectedInput = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            ExpectedOutput = Transcoder.getTranscodedPath(
                Track,
                ExpectedInput,
                Path(DefaultConfig.getTranscodeDir(DefaultCD)),
            )

            print(f'ExIn: {ExpectedInput} {ExpectedInput.exists()}')
            print(f'ExOut: {ExpectedOutput} {ExpectedOutput.exists()}')
            print(f'ExTag: {TagPath} {TagPath.exists()}')
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()
            assert TagPath.exists()

            ExpectedTags = {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }
            Tags = tagger.readTagFile(TagPath)

            assert Tags == ExpectedTags


@pytest.mark.parametrize(
    'MsgLevel,Expected,Unexpected',
    [ ('debug', [ 'DEBUG', 'INFO', 'WARNING', 'ERROR' ], []),
      ('info', [ 'INFO', 'WARNING', 'ERROR' ], [ 'DEBUG' ]),
      ('warning', [ 'WARNING', 'ERROR' ], [ 'DEBUG', 'INFO' ]),
      ('error', [ 'ERROR' ], [ 'DEBUG', 'INFO', 'WARNING' ]) ]
)
def test_main_msg_level(
        fs,
        monkeypatch,
        DefaultConfig,
        PatchedDefaultDiscID,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        caplog,
        MsgLevel,
        Expected,
        Unexpected
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    with monkeypatch.context() as M:
        # Make main set the caplog level.
        M.setattr(
            'logging.basicConfig',
            lambda **kwargs: caplog.set_level(getattr(
                logging,
                MsgLevel.upper()
            ))
        )

        # Generate some output
        def genOutput():
            logging.debug('debug')
            logging.info('info')
            logging.warning('warning')
            logging.error('error')
            return DefaultConfig

        M.setattr('dartt.config.readConfig', genOutput)

        # Set the message level.
        M.setattr('sys.argv', [ sys.argv[0], '--msg-level', MsgLevel ])

        main()

    for Text in Expected:
        assert Text in caplog.text

    for Text in Unexpected:
        assert Text not in caplog.text


def test_main_no_disc(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        PatchedUDisksCtlFactory,
        PatchedEmptyPyUdev,
        PatchedPassCommand,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()


@pytest.mark.skip
def test_main_monitor(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        DefaultDevices,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    Archiver = archiver.CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with monkeypatch.context() as M:
        Observer = None
        def startObserver(Observe: pyudev.MonitorObserver):
            print('Start observer')
            Observer = Observe
            M.setattr(
                Observer.monitor, 'poll',
                lambda timeout: DefaultDevices
            )
            Observer.start()

        def joinObserver(Observe: pyudev.MonitorObserver):
            # Trigger a disc event.
            Observe.join(10)

        def stopObserver():
            Observer.stop()

        def processCollection(
            Config: config.Config,
            Coll: collection.Collection,
        ):
            print('Process collection')
            for Disc in Coll.getAudioDiscs():
                Transcoder.transcode(Disc, Archiver, ArchiveTranscoder)
            stopObserver()

        M.setattr(
            'dartt.main.startObserver',
            lambda Obs: startObserver(Obs)
        )
        M.setattr(
            'dartt.main.joinObserver',
            lambda Obs: joinObserver(Obs)
        )
        M.setattr(
            'dartt.main.processCollection',
            lambda Config, Coll: processCollection(Config, Coll)
        )
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr(
            'sys.argv', [ sys.argv[0], '--monitor', '--msg-level', 'debug' ]
        )

        main()

        CDTracks =  DefaultCD.getTrackInfo()

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        ArchivePath = Path(DefaultConfig.getAudioArchiveDir())
        DiscIDPath = CD.getDiscIDPath(DefaultConfig)
        assert DiscIDPath.exists()


        for Track in AudioTracks:
            ExpectedInput = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            ExpectedOutput = Transcoder.getTranscodedPath(
                Track,
                ExpectedInput,
                Path(DefaltConfig.getTranscodeDir(DefaultCD)),
            )
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()


def test_main_id(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        capsys,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0], '--id' ])

        main()

        Captured = capsys.readouterr()

        assert DefaultDiscID.id in Captured.out


def test_main_transcode_missing(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    Archiver = archiver.CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = tagger.MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(ArchivedTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr('builtins.input', genInput)

        main()

        for ArchivedTrack, ArchivedPath in ArchivedTracks:
            TranscodedPath = Transcoder.getTranscodedPath(
                ArchivedTrack,
                ArchivedPath,
                Path(DefaultConfig.getTranscodeDir(DefaultCD)),
            )
            assert TranscodedPath.exists()
            assert not TranscodedPath.is_symlink()
            assert TranscodedPath.is_file()


@pytest.mark.parametrize(
    "ArchiveMode,RipMode,BDType,TranscoderType",
    itertools.product(
        ['iso', 'udf'], ['iso', 'udf'], ['tv', 'movie'], ['cp']
    )
)
def test_main_bd_dd(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultMainCommand,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        RipMode,
        BDType,
        TranscoderType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': RipMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    Archiver = archiver.DDArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        if RipMode == ArchiveMode:
            M.setattr('builtins.input', genInput)

        main()

        ArchivedPath = Archiver.getArchivedDiscPath(
            BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
        )
        assert ArchivedPath.exists()

        TranscodedPath = Transcoder.getTranscodedDiscPath(
            BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
        )
        assert TranscodedPath.exists()
        if TranscoderType == 'cp':
            assert not TranscodedPath.is_symlink()
            assert TranscodedPath.is_file()
        else:
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    "ArchiveMode,RipMode,BDType,TranscoderType",
    itertools.product(
        ['directory', 'iso', 'udf'],
        ['directory', 'tracks', 'iso', 'udf'],
        ['tv', 'movie'],
        ['cp'],
    )
)
def test_main_bd_makemkvcon(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVMakeMKVTree,
        MovieMakeMKVTree,
        TVTracks,
        MovieTracks,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedDefaultMainCommand,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        RipMode,
        BDType,
        TranscoderType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': RipMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = archiver.MakeMKVConArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        if RipMode == ArchiveMode:
            M.setattr('builtins.input', genInput)

        with TemporaryDirectory() as TempDir:
            MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

            main()

            ArchivedPath = Archiver.getArchivedDiscPath(
                BD,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            assert ArchivedPath.exists()

            Ripper = ripper.createVideoRipper(DefaultConfig, Path(TempDir))
            TranscodedDiscPath = common.getExpectedVideoTranscodedDiscPath(
                DefaultConfig,
                BD,
                ArchiveTranscoder,
                Ripper,
                Transcoder
            )
            match RipMode:
                case 'directory':
                    assert TranscodedDiscPath.exists()
                    if TranscoderType == 'cp':
                        assert not TranscodedDiscPath.is_symlink()
                        assert TranscodedDiscPath.is_dir()
                    else:
                        assert TranscodedDiscPath.is_symlink()
                        assert (
                            str(TranscodedDiscPath.readlink()) ==
                            str(ArchivedPath)
                        )
                case 'iso' | 'udf':
                    assert TranscodedDiscPath.exists()
                    if TranscoderType == 'cp':
                        assert not TranscodedDiscPath.is_symlink()
                        assert TranscodedDiscPath.is_file()
                    else:
                        assert TranscodedDiscPath.is_symlink()
                        assert (
                            str(TranscodedDiscPath.readlink()) ==
                            str(ArchivedPath)
                        )
                case 'tracks':
                    MakeMKVConCmd = MakeMKVCon(
                        DefaultConfig, '/usr/bin/makemkvcon', Path(TempDir)
                    )
                    for Track in MakeMKVConCmd.getTrackInfo(
                            DefaultBDDrive,
                            BD,
                            # Do not include 'Disc 1'.
                            TranscodedDiscPath.parent
                    ):
                        assert Track.RippedPath.exists()
                        assert Track.RippedPath.is_file()
                case _:
                    raise RuntimeError(f'Unknown video rip mode {RipMod}')


@pytest.mark.parametrize(
    "ArchiveMode,BDType,TranscoderType",
    itertools.product(['iso', 'udf'], ['tv', 'movie'], ['cp', 'ln'])
)
def test_main_bd_dd_transcode_missing(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultMainCommand,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        BDType,
        TranscoderType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    Archiver = archiver.DDArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr('builtins.input', genInput)

        main()

        TranscodedPath = Transcoder.getTranscodedDiscPath(
            BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
        )
        assert TranscodedPath.exists()
        if TranscoderType == 'cp':
            assert not TranscodedPath.is_symlink()
            assert TranscodedPath.is_file()
        else:
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    "TranscoderType,BDType,ArchiveMode",
    itertools.product(['cp', 'ln'], ['tv', 'movie'], ['iso', 'udf', 'directory']),
)
def test_main_bd_makemkvcon_transcode_missing(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        TVMakeMKVTree,
        MovieMakeMKVTree,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedDefaultMainCommand,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        TranscoderType,
        ArchiveMode,
        BDType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = archiver.MakeMKVConArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr('builtins.input', genInput)

        main()

        TranscodedPath = Transcoder.getTranscodedDiscPath(
            BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
        )
        assert TranscodedPath.exists()
        if TranscoderType == 'cp':
            assert not TranscodedPath.is_symlink()
            match ArchiveMode:
                case 'iso' | 'udf':
                    assert TranscodedPath.is_file()
                case 'directory':
                    assert TranscodedPath.is_dir()
                case _:
                    raise RuntimeError(
                        f'Unknown archive mode {ArchiveMode}'
                    )
        else:
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


def test_main_transcode_missing_no_archive(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultMusicBrainz,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    Archiver = archiver.CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = tagger.MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    AllArchivedTracks = ArchivedTracks
    NotArchivedTrack, NotArchivedPath = AllArchivedTracks[-1]
    assert NotArchivedPath.exists()
    NotArchivedPath.unlink()

    NotTranscodedPath = Transcoder.getTranscodedPath(
        NotArchivedTrack,
        NotArchivedPath,
        Path(DefaultConfig.getTranscodeDir(DefaultCD)),
    )
    assert not NotTranscodedPath.exists()

    ArchivedTracks.pop()

    Coll = collection.Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(DefaultCD)

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()

        for ArchivedTrack, ArchivedPath in ArchivedTracks:
            TranscodedPath = Transcoder.getTranscodedPath(
                ArchivedTrack,
                ArchivedPath,
                Path(DefaultConfig.getTranscodeDir(DefaultCD)),
            )
            assert TranscodedPath.exists()
            assert not TranscodedPath.is_symlink()
            assert TranscodedPath.is_file()

        assert not NotArchivedPath.exists()
        assert not NotTranscodedPath.exists()


@pytest.mark.parametrize(
    "ArchiveMode,BDType,TranscoderType",
    itertools.product(['iso', 'udf'], ['tv', 'movie'], ['cp', 'ln'])
)
def test_main_bd_dd_transcode_missing_no_archive(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        DefaultMusicBrainz,
        PatchedDefaultMainCommand,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
        ArchiveMode,
        BDType,
        TranscoderType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    Archiver = archiver.DDArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder =  (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

    assert ArchivedPath.exists()
    ArchivedPath.unlink()

    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not TranscodedPath.exists()

    Coll = collection.Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(BD)

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()

        assert not TranscodedPath.exists()


@pytest.mark.parametrize(
    "TranscoderType,BDType,ArchiveMode",
    itertools.product(
        ['cp', 'ln'], ['tv', 'movie'], ['iso', 'udf', 'directory']
    ),
)
def test_main_bd_makemkvcon_transcode_missing_no_archive(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        TVMakeMKVTree,
        MovieMakeMKVTree,
        DefaultMusicBrainz,
        PatchedDefaultMainCommand,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedLoopOnlyPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        TranscoderType,
        BDType,
        ArchiveMode,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/{TranscoderType}',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = archiver.MakeMKVConArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = (
        transcoder.CopyVideoTranscoder(DefaultConfig)
        if TranscoderType == 'cp'
        else transcoder.LinkVideoTranscoder(DefaultConfig)
    )
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

    assert ArchivedPath.exists()
    if ArchivedPath.is_file():
        ArchivedPath.unlink()
    else:
        assert ArchivedPath.is_dir()
        shutil.rmtree(ArchivedPath)

    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not TranscodedPath.exists()

    Coll = collection.Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(BD)

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()

        assert not TranscodedPath.exists()


def test_main_transcode_missing_copy(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultCopyConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/cp'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultCopyConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultCopyConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.CopyAudioTranscoder(DefaultCopyConfig)
    Tagger = tagger.MetaFlacTagger(DefaultCopyConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(ArchivedTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultCopyConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr('builtins.input', genInput)

        main()

        for ArchivedTrack, ArchivedPath in ArchivedTracks:
            TranscodedPath = Transcoder.getTranscodedPath(
                ArchivedTrack,
                ArchivedPath,
                Path(DefaultCopyConfig.getTranscodeDir(DefaultCD)),
            )
            assert TranscodedPath.exists()
            assert not TranscodedPath.is_symlink()
            assert TranscodedPath.is_file()


def test_main_transcode_missing_link(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultLinkConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/ln'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultLinkConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultLinkConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.LinkAudioTranscoder(DefaultLinkConfig)
    Tagger = tagger.MetaFlacTagger(DefaultLinkConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(ArchivedTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultLinkConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr('builtins.input', genInput)

        main()

        for ArchivedTrack, ArchivedPath in ArchivedTracks:
            TranscodedPath = Transcoder.getTranscodedPath(
                ArchivedTrack,
                ArchivedPath,
                Path(DefaultLinkConfig.getTranscodeDir(DefaultCD)),
            )
            assert TranscodedPath.exists()
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


def test_main_archive_missing_copy(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultCopyConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/cp'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultCopyConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultCopyConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.FlacTranscoder(DefaultCopyConfig, '/usr/bin/flac')
    Tagger = tagger.MetaFlacTagger(DefaultCopyConfig)

    # Make transcoded paths only exist.
    for TrackInfo in DefaultCD.getTrackInfo():
        Track = disc.AudioTrack(TrackInfo)
        ArchivedPath = Archiver.getArchivedPath(
            Track,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        TranscodedPath = Transcoder.getTranscodedPath(
            Track,
            ArchivedPath,
            Path(DefaultCopyConfig.getTranscodeDir(DefaultCD)),
        )
        assert not ArchivedPath.exists()
        assert not TranscodedPath.exists()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have copied')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultCopyConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.CDParanoiaArchiver.archive', lambda *Args: throw()
        )

        main()

        for TrackInfo in DefaultCD.getTrackInfo():
            Track = disc.AudioTrack(TrackInfo)
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedPath(
                Track,
                ArchivedPath,
                Path(DefaultCopyConfig.getTranscodeDir(DefaultCD)),
            )
            assert ArchivedPath.exists()
            assert ArchivedPath.is_file()
            assert TranscodedPath.exists()
            assert TranscodedPath.is_file()


def test_main_archive_missing_link(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedDefaultPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultLinkConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/ln'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultLinkConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultLinkConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.LinkAudioTranscoder(DefaultLinkConfig)
    Tagger = tagger.MetaFlacTagger(DefaultLinkConfig)

    # Make transcoded paths only exist.
    for TrackInfo in DefaultCD.getTrackInfo():
        Track = disc.AudioTrack(TrackInfo)
        ArchivedPath = Archiver.getArchivedPath(
            Track,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        TranscodedPath = Transcoder.getTranscodedPath(
            Track,
            ArchivedPath,
            Path(DefaultLinkConfig.getTranscodeDir(DefaultCD)),
        )
        assert not ArchivedPath.exists()
        assert not TranscodedPath.exists()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have linked')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultLinkConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.CDParanoiaArchiver.archive', lambda *Args: throw()
        )

        main()

        for TrackInfo in DefaultCD.getTrackInfo():
            Track = disc.AudioTrack(TrackInfo)
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedPath(
                Track,
                ArchivedPath,
                Path(DefaultLinkConfig.getTranscodeDir(DefaultCD)),
            )
            assert ArchivedPath.exists()
            assert ArchivedPath.is_file()
            assert TranscodedPath.exists()
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    'ArchiveMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_main_bd_dd_archive_missing(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedDefaultMainCommand,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        BDType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/cp',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    Archiver = archiver.DDArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Make transcoded paths only exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not ArchivedPath.exists()
    assert not TranscodedPath.exists()

    TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
    TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have copied')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.DDArchiver.archive', lambda *Args: throw()
        )

        main()

        assert ArchivedPath.exists()
        assert ArchivedPath.is_file()
        assert TranscodedPath.exists()
        assert TranscodedPath.is_file()


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_main_bd_makemkvcon_archive_missing(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        TVMakeMKVTree,
        MovieMakeMKVTree,
        PatchedDefaultMainCommand,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        BDType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/cp',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = archiver.MakeMKVConArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Make transcoded paths only exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not ArchivedPath.exists()
    assert not TranscodedPath.exists()

    TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
    TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have copied')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.MakeMKVConArchiver.archive', lambda *Args: throw()
        )

        main()

        assert ArchivedPath.exists()
        assert ArchivedPath.is_file()
        assert TranscodedPath.exists()
        assert TranscodedPath.is_file()


def test_main_archive_missing_copy_no_disc(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultMusicBrainz,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultCopyConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/cp'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultCopyConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultCopyConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.CopyAudioTranscoder(DefaultCopyConfig)
    Tagger = tagger.MetaFlacTagger(DefaultCopyConfig)

    Coll = collection.Collection(DefaultCopyConfig, DefaultMusicBrainz)
    Coll.addDisc(DefaultCD)

    # Make transcoded paths only exist.
    for TrackInfo in DefaultCD.getTrackInfo():
        Track = disc.AudioTrack(TrackInfo)
        ArchivedPath = Archiver.getArchivedPath(
            Track,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        TranscodedPath = Transcoder.getTranscodedPath(
            Track,
            ArchivedPath,
            Path(DefaultCopyConfig.getTranscodeDir(DefaultCD)),
        )
        assert not ArchivedPath.exists()
        assert not TranscodedPath.exists()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have linked')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultCopyConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.CDParanoiaArchiver.archive', lambda *Args: throw()
        )

        main()

        for TrackInfo in DefaultCD.getTrackInfo():
            Track = disc.AudioTrack(TrackInfo)
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedPath(
                Track,
                ArchivedPath,
                Path(DefaultCopyConfig.getTranscodeDir(DefaultCD)),
            )
            assert ArchivedPath.exists()
            assert ArchivedPath.is_file()
            assert TranscodedPath.exists()
            assert TranscodedPath.is_file()
            assert not TranscodedPath.is_symlink()


def test_main_archive_missing_link_no_disc(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultCDDrive,
        DefaultCD,
        DefaultMusicBrainz,
        DefaultDiscID,
        PatchedDefaultDiscID,
        PatchedDefaultRipSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    DefaultLinkConfig = ToolConfig(
        {'audio': {'transcoder': '/usr/bin/ln'}}
    )

    Archiver = archiver.CDParanoiaArchiver(DefaultLinkConfig)
    ArchiveTranscoder = transcoder.FlacTranscoder(
        DefaultLinkConfig, '/usr/bin/flac'
    )
    Transcoder = transcoder.LinkAudioTranscoder(DefaultLinkConfig)
    Tagger = tagger.MetaFlacTagger(DefaultLinkConfig)

    Coll = collection.Collection(DefaultLinkConfig, DefaultMusicBrainz)
    Coll.addDisc(DefaultCD)

    # Make transcoded paths only exist.
    for TrackInfo in DefaultCD.getTrackInfo():
        Track = disc.AudioTrack(TrackInfo)
        ArchivedPath = Archiver.getArchivedPath(
            Track,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        TranscodedPath = Transcoder.getTranscodedPath(
            Track,
            ArchivedPath,
            Path(DefaultLinkConfig.getTranscodeDir(DefaultCD)),
        )
        assert not ArchivedPath.exists()
        assert not TranscodedPath.exists()

        TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
        TranscodedPath.touch()

    def throw():
        raise RuntimeError('Archived when should have linked')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultLinkConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.CDParanoiaArchiver.archive', lambda *Args: throw()
        )

        main()

        for TrackInfo in DefaultCD.getTrackInfo():
            Track = disc.AudioTrack(TrackInfo)
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedPath(
                Track,
                ArchivedPath,
                Path(DefaultLinkConfig.getTranscodeDir(DefaultCD)),
            )
            assert ArchivedPath.exists()
            assert ArchivedPath.is_file()
            assert TranscodedPath.exists()
            assert TranscodedPath.is_symlink()
            assert str(TranscodedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    'ArchiveMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_main_bd_dd_archive_missing_no_disc(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        DefaultMusicBrainz,
        PatchedDefaultMainCommand,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        BDType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/cp',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    Archiver = archiver.DDArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Make transcoded paths only exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not ArchivedPath.exists()
    assert not TranscodedPath.exists()

    TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
    TranscodedPath.touch()

    Coll = collection.Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(BD)

    def throw():
        raise RuntimeError('Archived when should have copied')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.DDArchiver.archive', lambda *Args: throw()
        )

        main()

        assert ArchivedPath.exists()
        assert ArchivedPath.is_file()
        assert TranscodedPath.exists()
        assert TranscodedPath.is_file()


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_main_bd_makemkvcon_archive_missing_no_disc(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        TVMakeMKVTree,
        MovieMakeMKVTree,
        DefaultMusicBrainz,
        PatchedDefaultMainCommand,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedEmptyPyUdev,
        PatchedUDisksCtlFactory,
        InputSequenceFactory,
        ArchiveMode,
        BDType,
):
    DefaultConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': f'/usr/bin/cp',
                'ripper': '/usr/bin/ln',
                'rip_mode': ArchiveMode,
                'transcoder': f'/usr/bin/cp',
                'tagger': '',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = archiver.MakeMKVConArchiver(DefaultConfig)
    ArchiveTranscoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Transcoder = transcoder.CopyVideoTranscoder(DefaultConfig)
    Tagger = tagger.NullVideoTagger(DefaultConfig)

    # Make transcoded paths only exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedDiscPath(
        BD, ArchivedPath, Path(DefaultConfig.getTranscodeDir(BD))
    )
    assert not ArchivedPath.exists()
    assert not TranscodedPath.exists()

    TranscodedPath.parent.mkdir(parents=True, exist_ok=True)
    TranscodedPath.touch()

    Coll = collection.Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(BD)

    def throw():
        raise RuntimeError('Archived when should have copied')

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'dartt.archiver.MakeMKVConArchiver.archive', lambda *Args: throw()
        )

        main()

        assert ArchivedPath.exists()
        assert ArchivedPath.is_file()
        assert TranscodedPath.exists()
        assert TranscodedPath.is_file()


def test_main_large_media(
        fs,
        MockMultiprocessingPool,
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        DefaultCD,
        PatchedDefaultDiscID,
        PatchedDefaultPyUdev,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    @dataclass
    class DiskUsage:
        free: int

    with monkeypatch.context() as M:
        DiscIDDict = mb.discIDToDict(DefaultDiscID)

        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'shutil.disk_usage',
            lambda Dir: DiskUsage(128) if str(Dir) == '/tmp'
            else DiskUsage(64*1024*1024*1024)
        )

        CDTracks =  DefaultCD.getTrackInfo()

        main()

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

        # Convert mock DiscID to real DscID.
        print(f'DiscIDDict: {DiscIDDict}')
        ExpectedDiscID = mb.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = DefaultCD.getDiscIDPath(DefaultConfig)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = mb.getDiscIDFromDict(ReadDiscIDDict)
        assert mb.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

        Archiver = archiver.CDParanoiaArchiver(DefaultConfig)
        ArchiveTranscoder = transcoder.FlacTranscoder(
            DefaultConfig, '/usr/bin/flac'
        )
        Transcoder = transcoder.FlacTranscoder(DefaultConfig, ' /usr/bin/flac')
        Tagger = tagger.MetaFlacTagger(DefaultConfig)

        ExpectedDiscInfo = DefaultCD.getDiscInfo()

        DiscInfoPath = DefaultCD.getDiscInfoPath(DefaultConfig)
        assert DiscInfoPath.exists()
        with open(DiscInfoPath, 'rb') as InFile:
            ReadDiscInfoDict = tomllib.load(InFile)

        ReadDiscInfo = mb.getDiscInfoFromDict(DefaultConfig, ReadDiscInfoDict)
        assert ReadDiscInfo == ExpectedDiscInfo

        for Track in AudioTracks:
            TagPath = Tagger.getTagPath(Track)
            ExpectedInput = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            ExpectedOutput = Transcoder.getTranscodedPath(
                Track,
                ExpectedInput,
                Path(DefaultConfig.getTranscodeDir(DefaultCD)),
            )
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()
            ExpectedTags = {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }
            Tags = tagger.readTagFile(TagPath)
            assert Tags == ExpectedTags


def test_main_large_media_fail(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        DefaultCD,
        PatchedDefaultDiscID,
        PatchedDefaultPyUdev,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    @dataclass
    class DiskUsage:
        free: int

    with monkeypatch.context() as M:
        DiscIDDict = mb.discIDToDict(DefaultDiscID)

        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])
        M.setattr(
            'shutil.disk_usage',
            lambda Dir: DiskUsage(128)
        )

        CDTracks =  DefaultCD.getTrackInfo()

        with pytest.raises(
                RuntimeError, match='Insufficient space to rip media.*'
        ):
            main()
