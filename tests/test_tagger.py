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
import pytest
import sh
from tempfile import  TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, Sequence

from dartt.archiver import CDParanoiaArchiver, MakeMKVConArchiver
import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper, MakeMKVConRipper
from dartt.transcoder import (
    FlacTranscoder, CopyAudioTranscoder, LinkVideoTranscoder
)
from dartt.tagger import (
    MetaFlacTagger,
    NullVideoTagger,
    readTagFile,
    createAudioTaggerFromType,
    createAudioTagger,
    createVideoTaggerFromType,
    createVideoTagger,
)
import dartt.utils as utils

from . import common


@pytest.mark.parametrize(
    'TaggerType, ExpectedTagger',
    [
        ('metaflac', MetaFlacTagger),
    ]
)
def test_createAudioTaggerFromType(TaggerType, ExpectedTagger, DefaultConfig):
    Tagger = createAudioTaggerFromType(DefaultConfig, TaggerType)
    assert isinstance(Tagger, ExpectedTagger)


@pytest.mark.parametrize(
    'TaggerType, ExpectedTagger',
    [
        ('metaflac', MetaFlacTagger),
    ]
)
def test_createAudioTagger(TaggerType, ExpectedTagger, ToolConfig):
    Config = ToolConfig(
        {
            'audio': {
                'tagger': f'/usr/bin/{TaggerType}',
            }
        }
    )
    Tagger = createAudioTagger(Config)
    assert isinstance(Tagger, ExpectedTagger)


@pytest.mark.parametrize(
    'TaggerType, ExpectedTagger',
    [
        ('', NullVideoTagger),
    ]
)
def test_createVideoTaggerFromType(TaggerType, ExpectedTagger, DefaultConfig):
    Tagger = createVideoTaggerFromType(DefaultConfig, TaggerType)
    assert isinstance(Tagger, ExpectedTagger)


@pytest.mark.parametrize(
    'TaggerCommand, ExpectedTagger',
    [
        ('', NullVideoTagger),
    ]
)
def test_createVideoTagger(TaggerCommand, ExpectedTagger, ToolConfig):
    Config = ToolConfig(
        {
            'video': {
                'tagger': TaggerCommand,
            }
        }
    )
    Tagger = createVideoTagger(Config)
    assert isinstance(Tagger, ExpectedTagger)


def test_tag(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = CopyAudioTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        TranscodedPath = Transcoder.transcode(
            ArchivedTrack,
            ArchivedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        TagPath = Tagger.tag(ArchivedTrack, TranscodedPath)

        ExpectedInput = TranscodedPath
        ExpectedTagfile = common.getExpectedAudioTagPath(
            DefaultConfig, ArchivedTrack
        )

        ExpectedTags = {
            'TITLE': f'{ArchivedTrack.Title}',
            'ALBUM': f'{ArchivedTrack.Disc.Title}',
            'TRACKNUMBER': f'{ArchivedTrack.Number}',
            'ARTIST': f'{ArchivedTrack.Artist}',
            'PERFORMER': f'{ArchivedTrack.Artist}',
        }

        assert ExpectedInput.exists()
        assert TagPath == ExpectedTagfile
        Tags = readTagFile(TagPath)
        assert Tags == ExpectedTags

        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()


def test_no_dup_tags(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = CopyAudioTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    TagPaths = []
    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        TranscodedPath = Transcoder.transcode(
            ArchivedTrack,
            ArchivedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        TagPaths.append(Tagger.tag(ArchivedTrack, TranscodedPath))
        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()

    # Tag again, verify we didn't add any tags and that we created the tag file.
    for Name, Command in PatchedDefaultTagSubprocess.items():
        Command.reset()

    NewTagPaths = []
    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        TranscodedPath = Transcoder.getTranscodedPath(
            ArchivedTrack,
            ArchivedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )
        assert TranscodedPath.exists()
        NewTagPaths.append(Tagger.tag(ArchivedTrack, TranscodedPath))
        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()

    assert NewTagPaths == TagPaths

    for TagPath, (ArchivedTrack, ArchivedPath) in zip(TagPaths, ArchivedTracks):
        assert TagPath.exists()
        Tags = readTagFile(TagPath)
        ExpectedTags = {
            'TITLE': f'{ArchivedTrack.Title}',
            'ALBUM': f'{ArchivedTrack.Disc.Title}',
            'TRACKNUMBER': f'{ArchivedTrack.Number}',
            'ARTIST': f'{ArchivedTrack.Artist}',
            'PERFORMER': f'{ArchivedTrack.Artist}',
        }
        assert Tags == ExpectedTags


def test_tag_disc(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTagDiscSubprocessFactory,
        DefaultCueTags,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)


    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedPath = Ripper.getRippedDiscPath(
            DefaultCD, Archiver, ArchiveTranscoder
        )
        TranscodedPath = Transcoder.getTranscodedDiscPath(
            DefaultCD,
            RippedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )

        PatchedDefaultTagDiscSubprocessFactory(TranscodedPath)

        RippedPath = Ripper.ripDisc(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        TranscodedPath = Transcoder.transcodeDisc(
            DefaultCD,
            RippedPath,
            Path(DefaultConfig.getTranscodeDir(DefaultCD)),
        )


    CueFile = TranscodedPath.with_suffix('.cue')
    DefaultCD.writeCue(CueFile, TranscodedPath)
    assert CueFile.exists()

    ExpectedTagPath = common.getExpectedAudioTagDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )
    TagPath = Tagger.tagDisc(DefaultCD, TranscodedPath)

    ExpectedCue = common.getExpectedCue(DefaultCD, TranscodedPath)
    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue

    assert TagPath.exists()

    Tags = readTagFile(TagPath)
    ExpectedTags = DefaultCueTags(TranscodedPath)[0]

    assert Tags == ExpectedTags


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'directory'], ['tv', 'movie'])
)
def test_bd_tag_disc(
        fs,
        ArchiveMode,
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

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': '/usr/bin/ln',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Transcoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

    TranscodedPath = Transcoder.transcodeDisc(
        BD, ArchivedPath, Path(DefaultMakeMKVConConfig.getTranscodeDir(BD))
    )
    TagPath = Tagger.tagDisc(BD, TranscodedPath)

    ExpectedInput = TranscodedPath
    ExpectedTagfile = common.getExpectedVideoTagDiscPath(
        DefaultMakeMKVConConfig, BD
    )

    assert ExpectedInput.exists()
    assert TagPath == ExpectedTagfile
    assert not TagPath.exists()


@pytest.mark.parametrize('BDType', ['tv', 'movie'])
def test_bd_tag_tracks(
        fs,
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

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': 'directory',
                'ripper': '/usr/bin/makemkvcon',
                'rip_mode': 'tracks',
                'archive_transcoder': '/usr/bin/cp',
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Transcoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        Ripper = MakeMKVConRipper(DefaultMakeMKVConConfig, Path(TempDir))

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        RippedTracks = Ripper.rip(
            DefaultBDDrive, BD, Archiver, ArchiveTranscoder
        )

        for RippedTrack, RippedPath in RippedTracks:
            TranscodedPath = Transcoder.transcode(
                RippedTrack,
                RippedPath,
                Path(DefaultMakeMKVConConfig.getTranscodeDir(BD)),
            )

            TagPath = Tagger.tag(RippedTrack, TranscodedPath)

            ExpectedInput = TranscodedPath
            ExpectedTagfile = common.getExpectedVideoTagPath(
                DefaultMakeMKVConConfig, RippedTrack
            )

            assert ExpectedInput.exists()
            assert TagPath == ExpectedTagfile
            assert not TagPath.exists()
