#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>

# SPDX-License-Identifier: AGPL-3.0-or-later

# Copyright 2023 David A. Greene

# This file is part of dartt

# dartt is free software: you can redistribute it and/or modify it under the
# terms of the GNU Affero General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option) any
# later version.

# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU Affero General Public License along
# with dartt. If not, see <https://www.gnu.org/licenses/>.

import itertools
from pathlib import Path
import pyfakefs
import pytest
import sh
from tempfile import  TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, Sequence

from dartt.archiver import CDParanoiaArchiver, DDArchiver, MakeMKVConArchiver
import dartt.audiocd as audiocd
import dartt.disc as disc
from dartt.makemkvcon import MakeMKVCon
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import (
    CDParanoiaRipper,
    DDRipper,
    LinkAudioRipper,
    LinkVideoRipper,
    MakeMKVConRipper,
    createAudioRipper,
    createAudioRipperFromType,
    createVideoRipper,
    createVideoRipperFromType,
)
from dartt.tagger import MetaFlacTagger, NullVideoTagger
from dartt.transcoder import (
    AudioTranscoder, FlacTranscoder, LinkVideoTranscoder
)
import dartt.utils as utils

from . import  common


@pytest.mark.parametrize(
    'RipperType, ExpectedRipper',
    [
        ('cdparanoia', CDParanoiaRipper),
        ('ln', LinkAudioRipper),
    ]
)
def test_createAudioRipperFromType(RipperType, ExpectedRipper, DefaultConfig):
    with TemporaryDirectory() as TempDir:
        Ripper = createAudioRipperFromType(
            DefaultConfig, RipperType, Path(TempDir)
        )
        assert isinstance(Ripper, ExpectedRipper)


@pytest.mark.parametrize(
    'RipperType, ExpectedRipper',
    [
        ('cdparanoia', CDParanoiaRipper),
        ('ln', LinkAudioRipper),
    ]
)
def test_createAudioRipper(RipperType, ExpectedRipper, ToolConfig):
    Config = ToolConfig(
        {
            'audio': {
                'ripper': f'/usr/bin/{RipperType}',
            }
        }
    )
    with TemporaryDirectory() as TempDir:
        Ripper = createAudioRipper(Config, Path(TempDir))
        assert isinstance(Ripper, ExpectedRipper)


@pytest.mark.parametrize(
    'RipperType, ExpectedRipper, RipMode',
    [
        ('dd', DDRipper, 'udf'),
        ('dd', DDRipper, 'iso'),
        ('makemkvcon', MakeMKVConRipper, 'iso'),
        ('makemkvcon', MakeMKVConRipper, 'udf'),
        ('makemkvcon', MakeMKVConRipper, 'directory'),
        ('ln', LinkVideoRipper, 'udf'),
        ('ln', LinkVideoRipper, 'iso'),
        ('ln', LinkVideoRipper, 'directory'),
    ]
)
def test_createVideoRipperFromType(
        RipperType, ExpectedRipper, RipMode, ToolConfig
):
    TestConfig = ToolConfig(
        {
            'video': {
                'ripper': f'/usr/bin/{RipperType}',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )
    with TemporaryDirectory() as TempDir:
        Ripper = createVideoRipperFromType(
            TestConfig, RipperType, Path(TempDir)
        )
        assert isinstance(Ripper, ExpectedRipper)


@pytest.mark.parametrize(
    'RipperType, ExpectedRipper, RipMode',
    [
        ('dd', DDRipper, 'udf'),
        ('dd', DDRipper, 'iso'),
        ('makemkvcon', MakeMKVConRipper, 'iso'),
        ('makemkvcon', MakeMKVConRipper, 'udf'),
        ('makemkvcon', MakeMKVConRipper, 'directory'),
        ('ln', LinkVideoRipper, 'udf'),
        ('ln', LinkVideoRipper, 'iso'),
        ('ln', LinkVideoRipper, 'directory'),
    ]
)
def test_createVideoRipper(RipperType, ExpectedRipper, RipMode, ToolConfig):
    TestConfig = ToolConfig(
        {
            'video': {
                'ripper': f'/usr/bin/{RipperType}',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )
    with TemporaryDirectory() as TempDir:
        Ripper = createVideoRipper(TestConfig, Path(TempDir))
        assert isinstance(Ripper, ExpectedRipper)


def test_rip(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))
        RippedTracks = Ripper.rip(DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder)

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), disc.AudioTrack(CDTrack)
            )

            assert str(RippedPath) == str(ExpectedPath)
            assert RippedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_rerip(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    # Make some ripped tracks exist.
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
            ArchivedPath.touch()

    # Say that we want to skip ripping existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks) // 2)]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        assert len(RippedTracks) == len(CDTracks) // 2

        for RippedTrack, RippedPath in RippedTracks:
            assert RippedPath.exists()


def test_rerip_none(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    # Make all ripped tracks exist.
    for Track in CDTracks:
        ArchivedPath = Archiver.getArchivedPath(
            Track,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
        ArchivedPath.touch()

    # Say that we want to skip ripping existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

    assert len(RippedTracks) == 0


def test_rip_multiple_media(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DiscIDFactory: Callable,
        DefaultMusicBrainz,
        PatchedMusicBrainzFactory: Callable,
        PatchedDefaultRipSubprocess,
        PatchedDiscIDFactory,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    PatchedMusicBrainzFactory(common.MockMusicBrainz().infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')
    PatchedDiscIDFactory(DiscIDIncludeOptional=True, DiscIDID=DiscID.id)

    CD = audiocd.AudioCD(DiscID, DefaultMusicBrainz)
    CDTracks =  CD.getTrackInfo()

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, CD, Archiver, ArchiveTranscoder
        )

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), CDTrack in zip(RippedTracks, CDTracks):
            print(f'NumTitle: {CDTrack.Disc.DiscNumTitle}')
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), disc.AudioTrack(CDTrack)
            )

            assert str(RippedPath) == str(ExpectedPath)
            assert RippedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_rip_extra_args(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    RipperArgs = ['-f']
    DefaultConfig['audio']['ripper_args'] = RipperArgs

    CDTracks =  DefaultCD.getTrackInfo()

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig,
                Path(TempDir),
                disc.AudioTrack(CDTrack),
                RipperArgs,
            )

            assert RippedPath == ExpectedPath
            assert RippedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_rerip_extra_args(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    RipperArgs = ['-f']
    DefaultConfig['audio']['ripper_args'] = RipperArgs

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    # Make some ripped tracks exist.
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
            ArchivedPath.touch()

    # Say that we want to skip ripping existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks) // 2)]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        assert len(RippedTracks) == len(CDTracks) // 2

        for RippedTrack, RippedPath in RippedTracks:
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), RippedTrack, RipperArgs
            )
            assert str(RippedPath) == str(ExpectedPath)
            assert ExpectedPath.exists()


def test_rip_disc(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))
        RippedDisc = Ripper.ripDisc(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        ExpectedPath = common.getExpectedAudioRippedDiscPath(
            DefaultConfig, Path(TempDir), DefaultCD
        )

        assert str(RippedDisc) == str(ExpectedPath)
        assert RippedDisc.exists()


@pytest.mark.parametrize(
    'RipMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_bd_dd_rip_disc(
        fs,
        ToolConfig,
        RipMode,
        BDType,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDRipSubprocessFactory(BDTree, BDTree)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/dd',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')
        ExpectedPath = common.getExpectedVideoDDRippedPath(
            DefaultDDConfig, Path(TempDir)
        )

        Ripper = DDRipper(DefaultDDConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        assert str(RippedPath) == str(ExpectedPath)
        assert RippedPath.exists()


@pytest.mark.parametrize(
    'Separator, Tag, ExpectedName, ExpectedSeason, RipMode',
    [
        ('-', 'Season 1', 'Fake BD', 'Season 1', 'udf'),
        ('-', 'Season 1', 'Fake BD', 'Season 1', 'iso'),
        (';', 'season 1', 'Fake BD', 'season 1', 'udf'),
        (';', 'season 1', 'Fake BD', 'season 1', 'iso'),
        (':', 'Season 1', 'Fake BD', 'Season 1', 'udf'),
        (':', 'Season 1', 'Fake BD', 'Season 1', 'iso'),
        (':', 'The Beginning', 'Fake BD : The Beginning', None, 'udf'),
        (':', 'The Beginning', 'Fake BD : The Beginning', None, 'iso'),
        ('%', 'Season 1', 'Fake BD % Season 1', None, 'udf'),
        ('%', 'Season 1', 'Fake BD % Season 1', None, 'iso'),
    ]
)
def test_bd_dd_rip_titles(
        Separator,
        Tag,
        ExpectedName,
        ExpectedSeason,
        fs,
        ToolConfig,
        RipMode,
        DefaultBDDrive,
        BDTreeFactory,
        BDFactory,
        PatchedBDDDRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = common.MockBDTree()
    UDF = common.MockUDFTree()
    PatchedUDisksCtlFactory(BD, UDF)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/dd',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    BDTree = BDTreeFactory(NoXML=False, SepChar=Separator, Suffix=Tag)

    PatchedBDDDRipSubprocessFactory(BDTree, BDTree)

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)

    BD = BDFactory(BDTree)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')
        ExpectedPath = common.getExpectedVideoDDRippedPath(
            DefaultDDConfig, Path(TempDir)
        )

        Ripper = DDRipper(DefaultDDConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        assert str(RippedPath) == str(ExpectedPath)
        assert RippedPath.exists()


@pytest.mark.parametrize(
    'RipMode, BDType', itertools.product(['udf', 'iso'], ['tv', 'movie'])
)
def test_bd_dd_rerip(
        fs,
        monkeypatch,
        RipMode,
        BDType,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDRipSubprocessFactory,
        InputSequenceFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDRipSubprocessFactory(BDTree, BDTree)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/dd',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)

    Name, Season = BD.getNameAndSeason()
    Num = BD.getNum()

    match RipMode:
        case 'udf':
            Ext = '.udx'
        case 'iso':
            Ext = '.isx'
        case _:
            raise RuntimeError(f'Unsupported rip mode {RipMode}')

    # Make the archive exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    ArchivedPath.parent.mkdir(parents=True)
    ArchivedPath.touch()

    # Say that we want to skip ripping.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')
        Ripper = DDRipper(DefaultDDConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        assert RippedPath == ArchivedPath


@pytest.mark.parametrize(
    'RipMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_rip_disc(
        RipMode,
        BDType,
        fs,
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
        PatchedBDMakeMKVConRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        Ripper = MakeMKVConRipper(DefaultMakeMKVConConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        ExpectedPath = common.getExpectedVideoMakeMKVConRippedPath(
            DefaultMakeMKVConConfig, Path(TempDir)
        )
        print(f'RippedPath: {RippedPath} {RippedPath.exists()}')
        assert str(ExpectedPath) == str(RippedPath)
        assert RippedPath.exists()

        match RipMode:
            case 'directory':
                assert RippedPath.is_dir()
                assert (RippedPath / 'BDMV').exists()
                assert (RippedPath / 'BDMV').is_dir()
                assert (RippedPath / 'CERTIFICATE').exists()
                assert (RippedPath / 'CERTIFICATE').is_dir()
                assert (RippedPath / 'MAKEMKV').exists()
                assert (RippedPath / 'MAKEMKV').is_dir()
            case 'iso':
                assert RippedPath.is_file()
                Expected = common.getExpectedISOOutput(MakeMKVTree)
                Output = common.getFileContents(RippedPath)
                assert Output == Expected
            case 'udf':
                assert RippedPath.is_file()
                Expected = common.getExpectedUDFOutput(MakeMKVTree)
                Output = common.getFileContents(RippedPath)
                assert Output == Expected
            case _:
                raise RuntimeError(f'Unsupported rip mode {RipMode}')


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_rip_tracks(
        ArchiveMode,
        BDType,
        fs,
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
        PatchedBDMakeMKVConRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': ArchiveMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': 'tracks',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        # Make the archive available.  In directory mode, it will be used for
        # ripping.
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path(TempDir), ArchiveTranscoder, Tagger
        )

        MakeMKVConCmd = MakeMKVCon(
            DefaultMakeMKVConConfig, '/usr/bin/makemkvcon', Path(TempDir)
        )

        ExpectedTracks = common.getExpectedBDTracks(
            DefaultMakeMKVConConfig, BD, Path(TempDir)
        )
        if ArchiveMode == 'directory':
            for ExpectedTrack in ExpectedTracks:
                ExpectedTrack.SourceFile = str(
                    ArchivedPath /
                    'BDMV' /
                    'PLAYLIST' /
                    Path(ExpectedTrack.SourceFile).name
                )


        Ripper = MakeMKVConRipper(DefaultMakeMKVConConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        # Rip directory does not have a suffix.
        ExpectedPath = common.getExpectedVideoMakeMKVConRippedPath(
            DefaultMakeMKVConConfig, Path(TempDir)
        ).with_suffix('')

        assert ExpectedPath.exists()
        assert ExpectedPath.is_dir()

        assert len(RippedTracks) == len(ExpectedTracks)

        for ExpectedTrack, (RippedTrack, RippedPath) in zip(
                ExpectedTracks, RippedTracks
        ):
            print(f'RippedPath: {RippedPath} {RippedPath.exists()}')
            assert RippedPath.exists()
            assert RippedPath.is_file()
            assert RippedTrack == ExpectedTrack
            if ArchiveMode == 'directory':
                assert RippedTrack.SourceFile == str(
                    ArchivedPath /
                    'BDMV' /
                    'PLAYLIST' /
                    Path(ExpectedTrack.SourceFile).name
                )


@pytest.mark.parametrize(
    'Separator, Tag, ExpectedName, ExpectedSeason, RipMode, BDType',
    [
        ('-', 'Season 1', 'Fake BD', 'Season 1', 'iso', 'tv'),
        ('-', 'Season 1', 'Fake BD', 'Season 1', 'udf', 'tv'),
        (';', 'season 1', 'Fake BD', 'season 1', 'directory', 'tv'),
        (':', 'Season 1', 'Fake BD', 'Season 1', 'iso', 'tv'),
        (':', 'Season 1', 'Fake BD', 'Season 1', 'udf', 'tv'),
        (
            ':',
            'The Beginning',
            'Fake BD : The Beginning',
            None,
            'directory',
            'movie'
        ),
        ('%', 'Season 1', 'Fake BD % Season 1', None, 'iso', 'movie'),
        ('%', 'Season 1', 'Fake BD % Season 1', None, 'udf', 'movie'),
        ('%', 'Season 1', 'Fake BD % Season 1', None, 'directory', 'movie'),
    ]
)
def test_bd_makemkvcon_rip_titles(
        Separator,
        Tag,
        ExpectedName,
        ExpectedSeason,
        RipMode,
        BDType,
        fs,
        ToolConfig,
        DefaultBDDrive,
        BDTreeFactory,
        BDFactory,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        MakeMKVTreeFactory,
        PatchedBDMakeMKVConRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    BDTree = BDTreeFactory(NoXML=False, SepChar=Separator, Suffix=Tag)
    MakeMKVTree = MakeMKVTreeFactory(NoXML=False, SepChar=Separator, Suffix=Tag)

    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)

    BD = BDFactory(BDTree)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        Ripper = MakeMKVConRipper(DefaultMakeMKVConConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        ExpectedPath = common.getExpectedVideoMakeMKVConRippedPath(
            DefaultMakeMKVConConfig, Path(TempDir)
        )
        print(f'RippedPath: {RippedPath} {RippedPath.exists()}')
        assert str(ExpectedPath) == str(RippedPath)
        assert RippedPath.exists()

        match RipMode:
            case 'directory':
                assert RippedPath.is_dir()
                assert (RippedPath / 'BDMV').exists()
                assert (RippedPath / 'BDMV').is_dir()
                assert (RippedPath / 'CERTIFICATE').exists()
                assert (RippedPath / 'CERTIFICATE').is_dir()
                assert (RippedPath / 'MAKEMKV').exists()
                assert (RippedPath / 'MAKEMKV').is_dir()
            case 'iso':
                assert RippedPath.is_file()
                Expected = common.getExpectedISOOutput(MakeMKVTree)
                Output = common.getFileContents(RippedPath)
                assert Output == Expected
            case 'udf':
                assert RippedPath.is_file()
                Expected = common.getExpectedUDFOutput(MakeMKVTree)
                Output = common.getFileContents(RippedPath)
                assert Output == Expected
            case _:
                raise RuntimeError(f'Unsupported rip mode {RipMode}')


@pytest.mark.parametrize(
    'RipMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_rerip(
        fs,
        monkeypatch,
        RipMode,
        BDType,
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
        PatchedDefaultBDPyUdev,
        PatchedBDMakeMKVConRipSubprocessFactory,
        InputSequenceFactory,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)

    Name, Season = BD.getNameAndSeason()
    Num = BD.getNum()

    match RipMode:
        case 'iso':
            Ext = '.iso'
        case 'udf':
            Ext = '.udf'
        case 'directory':
            Ext = ''
        case _:
            raise RuntimeError(f'Unsupported rip mode {RipMode}')

    # Make the archive exist.
    ArchivedPath = Archiver.getArchivedDiscPath(
        BD, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    ArchivedPath.parent.mkdir(parents=True)
    ArchivedPath.touch()

    # Say that we want to skip ripping.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        Ripper = MakeMKVConRipper(DefaultMakeMKVConConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        ExpectedPath = Path(TempDir) / f'rip{Ext}'

        assert RippedPath == ExpectedPath
        assert RippedPath.exists()


def test_audio_link_rip(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    with TemporaryDirectory() as TempDir:
        Ripper = LinkAudioRipper(DefaultConfig, Path(TempDir))
        RippedTracks = Ripper.rip(DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder)

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), (ArchivedTrack, ArchivedPath), CDTrack in zip(
                RippedTracks, ArchivedTracks, CDTracks
        ):
            ExpectedPath = Path(TempDir) / ArchivedPath.name

            assert str(RippedPath) == str(ExpectedPath)
            assert RippedPath.exists()
            assert RippedPath.is_symlink()
            assert str(RippedPath.readlink()) == str(ArchivedPath)
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_bd_link_rip(
        fs,
        BDType,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDArchiveSubprocessFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    DefaultLinkConfig = ToolConfig(
        {
            'video': {
                'archive': '/usr/bin/dd',
                'ripper': '/usr/bin/ln',
            }
        }
    )

    Archiver = DDArchiver(DefaultLinkConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultLinkConfig)
    Tagger = NullVideoTagger(DefaultLinkConfig)

    ArchivedPath = Archiver.archiveDisc(
        DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert ArchivedPath.exists()
    assert ArchivedPath.is_file()

    with TemporaryDirectory() as TempDir:
        Ripper = LinkVideoRipper(DefaultLinkConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        ExpectedRippedPath = Path(TempDir) / ArchivedPath.name

        assert RippedPath.exists()
        assert str(RippedPath) == str(ExpectedRippedPath)
        assert RippedPath.is_symlink()
        assert str(RippedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    'RipMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_link_rip(
        fs,
        monkeypatch,
        RipMode,
        BDType,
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
        InputSequenceFactory,
        PatchedBDMakeMKVConRipSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), BDTree)
    PatchedBDMakeMKVConRipSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': RipMode,
                'ripper': '/usr/bin/ln',
                'rip_mode': RipMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )


    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        assert ArchivedPath.exists()

        match RipMode:
            case 'iso' | 'udf':
                assert ArchivedPath.is_file()
            case 'directory':
                assert RipMode == 'directory'
                assert ArchivedPath.is_dir()
            case _:
                raise RuntimeError(f'Unsupported rip mode {RipMode}')

        Ripper = LinkVideoRipper(DefaultMakeMKVConConfig, Path(TempDir))

        RippedPath = Ripper.ripDisc(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        ExpectedRippedPath = Path(TempDir) / ArchivedPath.name

        assert RippedPath.exists()
        assert str(RippedPath) == str(ExpectedRippedPath)
        assert RippedPath.is_symlink()
        assert str(RippedPath.readlink()) == str(ArchivedPath)
