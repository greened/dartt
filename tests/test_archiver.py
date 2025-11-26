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
from tempfile import TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, Sequence
from dartt.archiver import (
    CDParanoiaArchiver,
    DDArchiver,
    MakeMKVConArchiver,
    createAudioArchiver,
    createAudioArchiverFromType,
    createVideoArchiver,
    createVideoArchiverFromType,
)
import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.tagger import MetaFlacTagger, NullVideoTagger

from dartt.transcoder import (
    AudioTranscoder,
    FlacTranscoder,
    CopyAudioTranscoder,
    LinkAudioTranscoder,
    CopyVideoTranscoder,
    LinkVideoTranscoder,
    createAudioTranscoderFromType,
    createVideoTranscoderFromType,
)
import dartt.utils as utils

from . import common


@pytest.mark.parametrize(
    'ArchiverType, ExpectedArchiver',
    [
        ('cdparanoia', CDParanoiaArchiver),
    ]
)
def test_createAudioArchiverFromType(
        ArchiverType, ExpectedArchiver, DefaultConfig
):
    Archiver = createAudioArchiverFromType(DefaultConfig, ArchiverType)
    assert isinstance(Archiver, ExpectedArchiver)


@pytest.mark.parametrize(
    'ArchiverType, ExpectedArchiver',
    [
        ('cdparanoia', CDParanoiaArchiver),
    ]
)
def test_createAudioArchiver(ArchiverType, ExpectedArchiver, ToolConfig):
    Config = ToolConfig(
        {
            'audio': {
                'archiver': f'/usr/bin/{ArchiverType}',
            }
        }
    )
    Archiver = createAudioArchiver(Config)
    assert isinstance(Archiver, ExpectedArchiver)


@pytest.mark.parametrize(
    'ArchiverType, ExpectedArchiver, ArchiveMode',
    [
        ('dd', DDArchiver, 'udf'),
        ('dd', DDArchiver, 'iso'),
        ('makemkvcon', MakeMKVConArchiver, 'iso'),
        ('makemkvcon', MakeMKVConArchiver, 'udf'),
        ('makemkvcon', MakeMKVConArchiver, 'directory'),
    ]
)
def test_createVideoArchiverFromType(
        ArchiverType, ExpectedArchiver, ArchiveMode, ToolConfig
):
    TestConfig = ToolConfig(
        {
            'video': {
                'archiver': f'/usr/bin/{ArchiverType}',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )
    Archiver = createVideoArchiverFromType(TestConfig, ArchiverType)
    assert isinstance(Archiver, ExpectedArchiver)


@pytest.mark.parametrize(
    'ArchiverType, ExpectedArchiver, ArchiveMode',
    [
        ('dd', DDArchiver, 'udf'),
        ('dd', DDArchiver, 'iso'),
        ('makemkvcon', MakeMKVConArchiver, 'iso'),
        ('makemkvcon', MakeMKVConArchiver, 'udf'),
        ('makemkvcon', MakeMKVConArchiver, 'directory'),
    ]
)
def test_createVideoArchiver(
        ArchiverType, ExpectedArchiver, ArchiveMode, ToolConfig
):
    TestConfig = ToolConfig(
        {
            'video': {
                'archiver': f'/usr/bin/{ArchiverType}',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )
    Archiver = createVideoArchiver(TestConfig)
    assert isinstance(Archiver, ExpectedArchiver)


def test_archive(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        ExpectedArchivedFile = common.getExpectedAudioArchivedPath(
            DefaultConfig, ArchivedTrack, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.flac'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_archive_disc(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that basic archiving of a disc works."""

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )
    ArchivedFile = Archiver.archiveDisc(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    print(f'ArchivedFile: {ArchivedFile}')
    print(f'ExpectedArchivedFile: {ExpectedArchivedFile}')
    assert str(ArchivedFile) == str(ExpectedArchivedFile)
    assert ArchivedFile.exists()
    assert ArchivedFile.suffix == '.flac'

    ExpectedTagfile = common.getExpectedAudioTagDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )
    assert ExpectedTagfile.exists()

    CueFile = ArchivedFile.with_suffix('.cue')
    ExpectedCue = common.getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_archive_lossy(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that archiving with a lossy transcoder results in archiving the
    ripped WAV file.

    """

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    monkeypatch.setattr(
        'dartt.transcoder.FlacTranscoder.isLossless', lambda self: False
    )

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        ExpectedArchivedFile = common.getExpectedAudioArchivedPath(
            DefaultConfig, ArchivedTrack, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.wav'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_archive_disc_lossy(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that archiving with a lossy transcoder results in archiving the
    ripped WAV file.

    """

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    monkeypatch.setattr(
        'dartt.transcoder.FlacTranscoder.isLossless', lambda self: False
    )

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.wav'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedTagfile = common.getExpectedAudioTagDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )

    ArchivedFile = Archiver.archiveDisc(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert str(ArchivedFile) == str(ExpectedArchivedFile)
    assert ArchivedFile.exists()

    ExpectedCue = common.getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_rearchive(
        fs,
        monkeypatch,
        InputSequenceFactory,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    ArchiverExt = Archiver.getFileExtension()
    TranscoderExt = ArchiveTranscoder.getFileExtension(ArchiverExt)

    Extension = TranscoderExt if ArchiveTranscoder.isLossless() else ArchiverExt

    # Make some ripped tracks exist.
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Archiver.getArchivedPath(Track, Extension)
            ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
            ArchivedPath.touch()

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks) // 2)]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedTracks) == len(CDTracks) // 2

    for ArchivedTrack, ArchivedPath in ArchivedTracks:
        ExpectedArchivedFile = common.getExpectedAudioArchivedPath(
            DefaultConfig, ArchivedTrack, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.flac'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_rearchive_disc(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that archiving an existing file works.

    """
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.flac'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedCue = common.getExpectedCue(DefaultCD, ExpectedArchivedFile)

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()
    CueFile.touch()

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedFile = Archiver.archiveDisc(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert str(ArchivedFile) == str(ExpectedArchivedFile)
    assert ArchivedFile.exists()

    ExpectedCue = common.getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_rearchive_none(
        fs,
        monkeypatch,
        InputSequenceFactory,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    ArchiverExt = Archiver.getFileExtension()
    TranscoderExt = ArchiveTranscoder.getFileExtension(ArchiverExt)

    Extension = TranscoderExt if ArchiveTranscoder.isLossless() else ArchiverExt

    # Make all ripped tracks exist.
    for Track in CDTracks:
        ArchivedPath = Archiver.getArchivedPath(Track, Extension)
        ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
        ArchivedPath.touch()

    # Say that we want to skip archiving existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedTracks = Archiver.archive(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedTracks) == 0


def test_rearchive_disc_no(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
        PatchedPassCommand,
):
    """Test that choosing not to rearchive does not generate a new archive."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.flac'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()
    CueFile.touch()

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedFile = Archiver.archiveDisc(
        DefaultCDDrive, DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert not ArchivedFile
    assert ExpectedArchivedFile.exists()
    assert CueFile.exists()


@pytest.mark.parametrize("ArchiverType,ArchiveTranscoderType", [
    Pair for Pair in itertools.product(['cdparanoia'], ['flac', 'cp', 'ln'])
])
def test_archive_get_file_extension(
        fs,
        DefaultConfig,
        ArchiverType,
        ArchiveTranscoderType,
):
    """Test that we can get a proper archive file extension."""
    Archiver = createAudioArchiverFromType(DefaultConfig, ArchiverType)
    ArchiveTranscoder = createAudioTranscoderFromType(
        DefaultConfig, ArchiveTranscoderType, '/some/exe'
    )

    match [ArchiverType, ArchiveTranscoderType]:
        case ['cdparanoia', 'flac']:
            ExpectedExt = '.flac'
        case ['cdparanoia', 'cp']:
            ExpectedExt = '.wav'
        case ['cdparanoia', 'ln']:
            ExpectedExt = '.wav'
        case _:
            raise RuntimeError(
                f'Unknown [Archiver, ArchiveTranscoder] = '
                f'[{ArchiverType}, {ArchiveTranscoderType}]'
            )

    ArchiverExt = Archiver.getFileExtension()
    TranscoderExt = ArchiveTranscoder.getFileExtension(ArchiverExt)

    Extension = TranscoderExt if ArchiveTranscoder.isLossless() else ArchiverExt

    assert Extension == ExpectedExt


@pytest.mark.parametrize(
    'ArchiveMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_bd_dd_archive(
        fs,
        ToolConfig,
        ArchiveMode,
        BDType,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
):
    """Test that basic video archiving works."""

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, BD, Archiver, ArchiveTranscoder
    )

    match ArchiveMode:
        case 'iso':
            assert ExpectedArchivedFile.suffix == '.isx'
        case 'udf':
            assert ExpectedArchivedFile.suffix == '.udx'
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        assert str(ArchivedPath) == str(ExpectedArchivedFile)
        assert ArchivedPath.exists()


@pytest.mark.parametrize(
    'ArchiveMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_bd_dd_rearchive(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        InputSequenceFactory,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        ArchiveMode,
        BDType,
):
    """Test that archiving an existing file works.

    """

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDF = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDF)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, BD, Archiver, ArchiveTranscoder
    )

    match ArchiveMode:
        case 'iso':
            assert ExpectedArchivedFile.suffix == '.isx'
        case 'udf':
            assert ExpectedArchivedFile.suffix == '.udx'
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        BDTree.make(Path(TempDir) / 'FakeBD')
        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        assert ArchivedPath == ExpectedArchivedFile
        assert ArchivedPath.exists()


@pytest.mark.parametrize(
    'ArchiveMode,BDType', itertools.product(['iso', 'udf'], ['tv', 'movie'])
)
def test_bd_dd_rearchive_no(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        BDType,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        InputSequenceFactory,
        PatchedBDDDArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        ArchiveMode,
):
    """Test that choosing not to rearchive does not generate a new archive."""

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    UDFTree = common.MockUDFTree()
    PatchedUDisksCtlFactory(BDTree, UDFTree)
    PatchedBDDDArchiveSubprocessFactory(BDTree, BDTree)

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
                'mkudffs': '/usr/bin/mkudffs',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, BD, Archiver, ArchiveTranscoder
    )

    match ArchiveMode:
        case 'iso':
            assert ExpectedArchivedFile.suffix == '.isx'
        case 'udf':
            assert ExpectedArchivedFile.suffix == '.udx'
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedPath = Archiver.archiveDisc(
        DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert ArchivedPath == ExpectedArchivedFile
    assert ArchivedPath.exists()


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_archive(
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
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        TVMakeMKVTree,
        MovieMakeMKVTree,
):
    """Test that basic video archiving works."""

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
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        BD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        assert ArchivedPath == ExpectedArchivedFile
        assert ArchivedPath.exists()

        match ArchiveMode:
            case 'iso':
                assert ArchivedPath.suffix == '.iso'
                assert ArchivedPath.is_file()
                Expected = common.getExpectedISOOutput(MakeMKVTree)
                Output = common.getFileContents(ArchivedPath)
                assert Output == Expected
            case 'udf':
                assert ArchivedPath.suffix == '.udf'
                assert ArchivedPath.is_file()
                Expected = common.getExpectedUDFOutput(MakeMKVTree)
                Output = common.getFileContents(ArchivedPath)
                assert Output == Expected
            case 'directory':
                assert ArchivedPath.suffix != '.iso'
                assert ArchivedPath.is_dir()
            case _:
                raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_rearchive(
        fs,
        ArchiveMode,
        BDType,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        TVBD,
        MovieBD,
        TVBDTree,
        MovieBDTree,
        TVTracks,
        MovieTracks,
        InputSequenceFactory,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        PatchedDefaultBDPyUdev,
        PatchedUDisksCtlFactory,
        TVMakeMKVTree,
        MovieMakeMKVTree,
):
    """Test that archiving an existing file works.

    """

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
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        BD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    match ArchiveMode:
        case 'iso' | 'udf':
            ExpectedArchivedFile.touch()
        case 'directory':
            ExpectedArchivedFile.mkdir()
        case _:
            raise RuntimeError(f'Unsupport archive mode {ArchiveMode}')

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    with TemporaryDirectory() as TempDir:
        MakeMKVTree.make(Path(TempDir) / 'FakeMakeMKVFS')

        ArchivedPath = Archiver.archiveDisc(
            DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
        )

        assert ArchivedPath == ExpectedArchivedFile
        assert ArchivedPath.exists()

        match ArchiveMode:
            case 'iso':
                assert ExpectedArchivedFile.suffix == '.iso'
                assert ExpectedArchivedFile.is_file()
                Expected = common.getExpectedUDFOutput(MakeMKVTree)
                Output = common.getFileContents(ExpectedArchivedFile)
                assert Output == Expected
            case 'udf':
                assert ExpectedArchivedFile.suffix == '.udf'
                assert ExpectedArchivedFile.is_file()
                Expected = common.getExpectedUDFOutput(MakeMKVTree)
                Output = common.getFileContents(ExpectedArchivedFile)
                assert Output == Expected
            case 'directory':
                assert ArchiveMode == 'directory'
                assert ExpectedArchivedFile.suffix != '.iso'
                assert ExpectedArchivedFile.is_dir()
            case _:
                raise RuntimeError(f'Unknown archive mode {ArchiveMode}')


@pytest.mark.parametrize(
    'ArchiveMode,BDType',
    itertools.product(['iso', 'udf', 'directory'], ['tv', 'movie'])
)
def test_bd_makemkvcon_rearchive_no(
        fs,
        ArchiveMode,
        BDType,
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
        InputSequenceFactory,
        PatchedBDMakeMKVConArchiveSubprocessFactory,
):
    """Test that choosing not to rearchive does not generate a new archive."""

    BD = TVBD if BDType == 'tv' else MovieBD
    BDTree = TVBDTree if BDType == 'tv' else MovieBDTree
    MakeMKVTree = TVMakeMKVTree if BDType == 'tv' else MovieMakeMKVTree
    BDTracks = TVTracks if BDType == 'tv' else MovieTracks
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
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        BD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    match ArchiveMode:
        case 'iso' | 'udf':
            ExpectedArchivedFile.touch()
        case 'directory':
            ExpectedArchivedFile.mkdir()
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedPath = Archiver.archiveDisc(
        DefaultBDDrive, BD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert ArchivedPath == ExpectedArchivedFile
    assert ArchivedPath.exists()

    with TemporaryDirectory() as TempDir:
        match ArchiveMode:
            case 'iso':
                assert ExpectedArchivedFile.suffix == '.iso'
                assert ExpectedArchivedFile.is_file()
                assert ExpectedArchivedFile.stat().st_size == 0
            case 'udf':
                assert ExpectedArchivedFile.suffix == '.udf'
                assert ExpectedArchivedFile.is_file()
                assert ExpectedArchivedFile.stat().st_size == 0
            case 'directory':
                assert ArchiveMode == 'directory'
                assert ExpectedArchivedFile.suffix != '.iso'
                assert ExpectedArchivedFile.is_dir()
            case _:
                raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')


@pytest.mark.parametrize("ArchiverType,ArchiveTranscoderType", [
    Pair for Pair in itertools.product(['makemkvcon', 'dd'], ['cp', 'ln'])
])
def test_bd_archive_get_file_extension(
        fs,
        ToolConfig,
        ArchiverType,
        ArchiveTranscoderType,
):
    """Test that we can get a proper archive file extension."""
    if ArchiverType == 'makemkvcon':
        for ArchiveMode in ['iso', 'udf', 'directory']:
            ArchiverConfig = ToolConfig(
                {
                    'video': {
                        'archive_mode': ArchiveMode,
                    }
                }
            )
            match ArchiveMode:
                case 'iso':
                    ExpectedExt = '.iso'
                case 'udf':
                    ExpectedExt = '.udf'
                case 'directory':
                    ExpectedExt = ''
                case _:
                    raise RuntimeError(
                        f'Unsupported archive mode {ArchiveMode}'
                    )

            Archiver = createVideoArchiverFromType(ArchiverConfig, ArchiverType)
            ArchiveTranscoder = createVideoTranscoderFromType(
                ArchiverConfig, ArchiveTranscoderType, '/some/exe'
            )
            ArchiverExt = Archiver.getFileExtension()
            TranscoderExt = ArchiveTranscoder.getFileExtension(ArchiverExt)

            Extension = (
                TranscoderExt if ArchiveTranscoder.isLossless() else ArchiverExt
            )

            assert Extension == ExpectedExt
    else:
        for ArchiveMode in ['iso', 'udf']:
            ArchiverConfig = ToolConfig(
                {
                    'video': {
                        'archive_mode': ArchiveMode,
                    }
                }
            )
            Archiver = createVideoArchiverFromType(ArchiverConfig, ArchiverType)
            ArchiveTranscoder = createVideoTranscoderFromType(
                ArchiverConfig, ArchiveTranscoderType, '/some/exe'
            )

            match ArchiveMode:
                case 'iso':
                    ExpectedExt = '.isx'
                case 'udf':
                    ExpectedExt = '.udx'
                case _:
                    raise RuntimeError(
                        f'Unsupported archive mode {ArchiveMode}'
                    )
            ArchiverExt = Archiver.getFileExtension()
            TranscoderExt = ArchiveTranscoder.getFileExtension(ArchiverExt)

            Extension = (
                TranscoderExt if ArchiveTranscoder.isLossless() else ArchiverExt
            )

            assert Extension == ExpectedExt
