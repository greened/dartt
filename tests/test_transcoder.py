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

from dartt.archiver import CDParanoiaArchiver, MakeMKVConArchiver
import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper, MakeMKVConRipper, createVideoRipper
from dartt.tagger import MetaFlacTagger, NullVideoTagger
from dartt.transcoder import (
    FlacTranscoder,
    LinkAudioTranscoder,
    CopyAudioTranscoder,
    LinkVideoTranscoder,
    CopyVideoTranscoder,
    createAudioTranscoderFromType,
    createAudioTranscoder,
    createAudioArchiveTranscoder,
    createVideoTranscoderFromType,
    createVideoTranscoder,
    createVideoArchiveTranscoder,
)
import dartt.utils as utils

from . import common


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('flac', FlacTranscoder),
        ('cp', CopyAudioTranscoder),
        ('ln', LinkAudioTranscoder),
    ]
)
def test_createAudioTranscoderFromType(
        TranscoderType, ExpectedTranscoder, DefaultConfig
):
    Transcoder = createAudioTranscoderFromType(
        DefaultConfig, TranscoderType, f'/usr/bin/{TranscoderType}'
    )
    assert isinstance(Transcoder, ExpectedTranscoder)


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('flac', FlacTranscoder),
        ('cp', CopyAudioTranscoder),
        ('ln', LinkAudioTranscoder),
    ]
)
def test_createAudioTranscoder(TranscoderType, ExpectedTranscoder, ToolConfig):
    Config = ToolConfig(
        {
            'audio': {
                'transcoder': f'/usr/bin/{TranscoderType}',
            }
        }
    )
    Transcoder = createAudioTranscoder(Config)
    assert isinstance(Transcoder, ExpectedTranscoder)


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('flac', FlacTranscoder),
        ('cp', CopyAudioTranscoder),
        ('ln', LinkAudioTranscoder),
    ]
)
def test_createAudioArchiveTranscoder(
        TranscoderType, ExpectedTranscoder, ToolConfig
):
    Config = ToolConfig(
        {
            'audio': {
                'archive_transcoder': f'/usr/bin/{TranscoderType}',
            }
        }
    )
    Transcoder = createAudioArchiveTranscoder(Config)
    assert isinstance(Transcoder, ExpectedTranscoder)


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('cp', CopyVideoTranscoder),
        ('ln', LinkVideoTranscoder),
    ]
)
def test_createVideoTranscoderFromType(
        TranscoderType, ExpectedTranscoder, DefaultConfig
):
    Transcoder = createVideoTranscoderFromType(
        DefaultConfig, TranscoderType, f'/usr/bin/{TranscoderType}'
    )
    assert isinstance(Transcoder, ExpectedTranscoder)


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('cp', CopyVideoTranscoder),
        ('ln', LinkVideoTranscoder),
    ]
)
def test_createVideoTranscoder(TranscoderType, ExpectedTranscoder, ToolConfig):
    Config = ToolConfig(
        {
            'video': {
                'transcoder': f'/usr/bin/{TranscoderType}',
            }
        }
    )
    Transcoder = createVideoTranscoder(Config)
    assert isinstance(Transcoder, ExpectedTranscoder)


@pytest.mark.parametrize(
    'TranscoderType, ExpectedTranscoder',
    [
        ('cp', CopyVideoTranscoder),
        ('ln', LinkVideoTranscoder),
    ]
)
def test_createVideoArchiveTranscoder(
        TranscoderType, ExpectedTranscoder, ToolConfig
):
    Config = ToolConfig(
        {
            'video': {
                'archive_transcoder': f'/usr/bin/{TranscoderType}',
            }
        }
    )
    Transcoder = createVideoArchiveTranscoder(Config)
    assert isinstance(Transcoder, ExpectedTranscoder)


def test_transcode(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTranscodeSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))
        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )
        for RippedTrack, RippedPath in RippedTracks:
            TranscodedPath = Transcoder.transcode(
                RippedTrack,
                RippedPath,
                Path(DefaultConfig.getTranscodeDir(DefaultCD)),
            )
            ExpectedInput = RippedPath
            ExpectedOutput = common.getExpectedAudioTranscodedPath(
                DefaultConfig,
                RippedTrack,
                Archiver,
                ArchiveTranscoder,
                Transcoder,
            )
            assert ExpectedInput.parent != ExpectedOutput.parent
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()


def test_transcode_multiple_media(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DiscIDFactory,
        DefaultMusicBrainz,
        PatchedDefaultTranscodeSubprocess,
        PatchedMusicBrainzFactory: Callable,
        PatchedDiscIDFactory,
):
    PatchedMusicBrainzFactory(common.MockMusicBrainz().infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')
    PatchedDiscIDFactory(DiscIDIncludeOptional=True, DiscIDID=DiscID.id)

    CD = audiocd.AudioCD(DiscID, DefaultMusicBrainz)

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, CD, Archiver, ArchiveTranscoder
        )
        for RippedTrack, RippedPath in RippedTracks:
            TranscodedPath = Transcoder.transcode(
                RippedTrack,
                RippedPath,
                Path(DefaultConfig.getTranscodeDir(CD)),
            )
            ExpectedInput = RippedPath
            ExpectedOutput = common.getExpectedAudioTranscodedPath(
                DefaultConfig,
                RippedTrack,
                Archiver,
                ArchiveTranscoder,
                Transcoder,
            )

            assert ExpectedInput.parent != ExpectedOutput.parent
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()


def test_transcode_disc(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTranscodeSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))
        RippedDisc = Ripper.ripDisc(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )
        TranscodedPath = Transcoder.transcodeDisc(
            DefaultCD,
            RippedDisc,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        ExpectedInput = RippedDisc
        ExpectedOutput = common.getExpectedAudioTranscodedDiscPath(
            DefaultConfig,
            DefaultCD,
            ArchiveTranscoder,
            Transcoder,
        )
        assert ExpectedInput.parent != ExpectedOutput.parent
        assert ExpectedInput.exists()
        assert str(TranscodedPath) == str(ExpectedOutput)
        assert ExpectedOutput.exists()


def test_audio_link_transcode(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedArchiveSubprocessFactory,
        PatchedDefaultArchiveSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = LinkAudioTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        ExpectedOutput = common.getExpectedAudioTranscodedPath(
            DefaultConfig,
            ArchivedTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
        )
        TranscodedPath = Transcoder.transcode(
            ArchivedTrack,
            ArchivedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        assert TranscodedPath.exists()
        assert str(TranscodedPath) == str(ExpectedOutput)
        assert TranscodedPath.is_symlink()
        assert str(TranscodedPath.readlink()) == str(ArchivedPath)


def test_audio_copy_transcode(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedArchiveSubprocessFactory,
        PatchedDefaultArchiveSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = CopyAudioTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        ExpectedOutput = common.getExpectedAudioTranscodedPath(
            DefaultConfig,
            ArchivedTrack,
            Archiver,
            ArchiveTranscoder,
            Transcoder,
        )
        TranscodedPath = Transcoder.transcode(
            ArchivedTrack,
            ArchivedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        assert TranscodedPath.exists()
        assert str(TranscodedPath) == str(ExpectedOutput)
        assert not TranscodedPath.is_symlink()
        assert TranscodedPath.is_file()


@pytest.mark.parametrize("ArchiverExtension,TranscoderType", [
    Pair for Pair in itertools.product(['.wav'], ['flac', 'cp', 'ln'])
])
def test_archive_get_file_extension(
        fs,
        DefaultConfig,
        ArchiverExtension,
        TranscoderType,
):
    """Test that we can get a proper archive file extension."""
    Transcoder = createAudioTranscoderFromType(
        DefaultConfig, TranscoderType, '/some/exe'
    )

    match TranscoderType:
        case 'flac':
            ExpectedExt = '.flac'
        case 'cp':
            ExpectedExt = ArchiverExtension
        case 'ln':
            ExpectedExt = ArchiverExtension
        case _:
            raise RuntimeError(f'Unknown Transcoder = {TranscoderType}')

    assert Transcoder.getFileExtension(ArchiverExtension) == ExpectedExt


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_link_transcode(
        fs,
        ToolConfig,
        ArchiveMode,
        BDType,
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
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultLinkConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': ArchiveMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': ArchiveMode,
                'transcoder': '/usr/bin/ln',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultLinkConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultLinkConfig)
    Transcoder = LinkVideoTranscoder(DefaultLinkConfig)
    Tagger = NullVideoTagger(DefaultLinkConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), Transcoder, Tagger
        )

        Ripper = createVideoRipper(DefaultLinkConfig, Path(TempDir))

        ExpectedOutput = common.getExpectedVideoTranscodedDiscPath(
            DefaultLinkConfig,
            BD,
            ArchiveTranscoder,
            Ripper,
            Transcoder,
        )

    TranscodedPath = Transcoder.transcodeDisc(
        BD, ArchivedPath, Path(DefaultLinkConfig.getTranscodeDir(BD))
    )

    assert TranscodedPath.exists()
    assert str(TranscodedPath) == str(ExpectedOutput)
    assert TranscodedPath.is_symlink()
    assert str(TranscodedPath.readlink()) == str(ArchivedPath)


@pytest.mark.parametrize(
    'ArchiveMode, BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_copy_transcode(
        fs,
        ToolConfig,
        ArchiveMode,
        BDType,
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
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultCopyConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_transcoder': '/usr/bin/cp',
                'archive_mode': ArchiveMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': ArchiveMode,
                'transcoder': '/usr/bin/cp',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultCopyConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultCopyConfig)
    Transcoder = LinkVideoTranscoder(DefaultCopyConfig)
    Tagger = NullVideoTagger(DefaultCopyConfig)

    CopyTranscoder = CopyVideoTranscoder(DefaultCopyConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        Ripper = createVideoRipper(DefaultCopyConfig, Path(TempDir))

        ExpectedOutput = common.getExpectedVideoTranscodedDiscPath(
            DefaultCopyConfig,
            BD,
            ArchiveTranscoder,
            Ripper,
            Transcoder,
        )

    TranscodedPath = CopyTranscoder.transcodeDisc(
        BD, ArchivedPath, Path(DefaultCopyConfig.getTranscodeDir(BD))
    )

    assert TranscodedPath.exists()
    assert str(TranscodedPath) == str(ExpectedOutput)
    assert not TranscodedPath.is_symlink()

    match ArchiveMode:
        case 'iso' | 'udf':
            assert TranscodedPath.is_file()
        case 'directory':
            assert TranscodedPath.is_dir()
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_copy_transcode_tracks(
        fs,
        ToolConfig,
        ArchiveMode,
        BDType,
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
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDMakeMKVConArchiveSubprocessFactory((BDTree, BDTracks), MakeMKVTree)

    DefaultCopyConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_transcoder': '/usr/bin/cp',
                'archive_mode': ArchiveMode,
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': 'tracks',
                'transcoder': '/usr/bin/cp',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultCopyConfig)
    ArchiveTranscoder = CopyVideoTranscoder(DefaultCopyConfig)
    Transcoder = CopyVideoTranscoder(DefaultCopyConfig)
    Tagger = NullVideoTagger(DefaultCopyConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        Ripper = MakeMKVConRipper(DefaultCopyConfig, Path(TempDir))

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), Transcoder, Tagger
        )

        RippedTracks = Ripper.rip(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        for RippedTrack, RippedPath in RippedTracks:
            ExpectedOutput = common.getExpectedVideoTranscodedPath(
                DefaultCopyConfig,
                RippedTrack,
                Archiver,
                ArchiveTranscoder,
                Transcoder,
            )

            TranscodedPath = Transcoder.transcode(
                RippedTrack,
                RippedPath,
                Path(DefaultCopyConfig.getTranscodeDir(BD)),
            )

            assert TranscodedPath.exists()
            assert TranscodedPath == ExpectedOutput
            assert TranscodedPath.is_file()


@pytest.mark.parametrize("ArchiverExtension,TranscoderType", [
    Pair for Pair in itertools.product(
        ['', '.iso', '.isx', '.udf', '.udx'], ['cp', 'ln']
    )
])
def test_archive_get_file_extension(
        fs,
        DefaultConfig,
        ArchiverExtension,
        TranscoderType,
):
    """Test that we can get a proper archive file extension."""
    Transcoder = createVideoTranscoderFromType(
        DefaultConfig, TranscoderType, '/some/exe'
    )

    match TranscoderType:
        case 'cp' | 'ln':
            ExpectedExt = ArchiverExtension
        case _:
            raise RuntimeError(f'Unknown Transcoder = {TranscoderType}')

    assert Transcoder.getFileExtension(ArchiverExtension) == ExpectedExt
