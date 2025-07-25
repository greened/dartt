#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging
from pathlib import Path
import  tomllib
import pyfakefs
import pytest
import pyudev
import sys
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.collection as collection
import dartt.config as config
import dartt.disc as disc
from dartt.main import main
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


def test_main_no_args(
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
    PatchedUDisksCtlFactory(common.MockBDTree())

    with monkeypatch.context() as M:
        DiscIDDict = mb.discIDToDict(DefaultDiscID)

        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        CDTracks =  DefaultCD.getTrackInfo()

        main()

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        RipPath = Path(DefaultConfig.getAudioArchiveDir())

        # Convert mock DiscID to real DscID.
        print(f'DiscIDDict: {DiscIDDict}')
        ExpectedDiscID = mb.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = DefaultCD.getDiscIDPath(DefaultConfig)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = mb.getDiscIDFromDict(ReadDiscIDDict)
        assert mb.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

        Ripper = ripper.CDParanoiaRipper(DefaultConfig)
        Transcoder = transcoder.FlacTranscoder(DefaultConfig)
        Tagger = tagger.MetaFlacTagger(DefaultConfig)

        ExpectedDiscInfo = DefaultCD.getDiscInfo()

        DiscInfoPath = DefaultCD.getDiscInfoPath(DefaultConfig)
        assert DiscInfoPath.exists()
        with open(DiscInfoPath, 'rb') as InFile:
            ReadDiscInfoDict = tomllib.load(InFile)

        ReadDiscInfo = mb.getDiscInfoFromDict(DefaultConfig, ReadDiscInfoDict)
        assert ReadDiscInfo == ExpectedDiscInfo

        for Track in AudioTracks:
            RippedPath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(RippedPath, Track)
            TagPath = Tagger.getTagPath(RippedPath, Track)
            ExpectedInput = Ripper.getArchivedPath(Track)
            ExpectedOutput = Transcoder.getTranscodedPath(Track)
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
    PatchedUDisksCtlFactory(common.MockBDTree())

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
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        PatchedUDisksCtlFactory,
        PatchedEmptyPyUdev,
):
    PatchedUDisksCtlFactory(common.MockBDTree())

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()


@pytest.mark.skip
def test_main_monitor(
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        DefaultDevices,
        PatchedDefaultTagSubprocess,
        PatchedDefaultMainCommand,
        PatchedUDisksCtlFactory,
):
    PatchedUDisksCtlFactory(common.MockBDTree())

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
                Disc.transcode(Config)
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

        RipPath = Path(DefaultConfig.getAudioArchiveDir())
        DiscIDPath = CD.getDiscIDPath(DefaultConfig)
        assert DiscIDPath.exists()

        Ripper = ripper.CDParanoiaRipper(DefaultConfig)
        Transcoder = transcoder.FlacTranscoder(DefaultConfig)

        for Track in AudioTracks:
            RippedPath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(RippedPath, Track)
            ExpectedInput = Ripper.getArchivedPath(Track)
            ExpectedOutput = Transcoder.getTranscodedPath(Track)
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()


def test_main_id(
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
    PatchedUDisksCtlFactory(common.MockBDTree())

    with monkeypatch.context() as M:
        M.setattr('dartt.config.readConfig', lambda: DefaultConfig)
        M.setattr('sys.argv', [ sys.argv[0], '--id' ])

        main()

        Captured = capsys.readouterr()

        assert DefaultDiscID.id in Captured.out
