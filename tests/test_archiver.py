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
    'ArchiverType, ExpectedArchiver',
    [
        ('dd', DDArchiver),
        ('makemkvcon', MakeMKVConArchiver),
    ]
)
def test_createVideoArchiverFromType(
        ArchiverType, ExpectedArchiver, DefaultConfig
):
    Archiver = createVideoArchiverFromType(DefaultConfig, ArchiverType)
    assert isinstance(Archiver, ExpectedArchiver)


@pytest.mark.parametrize(
    'ArchiverType, ExpectedArchiver',
    [
        ('dd', DDArchiver),
        ('makemkvcon', MakeMKVConArchiver),
    ]
)
def test_createVideoArchiver(ArchiverType, ExpectedArchiver, ToolConfig):
    Config = ToolConfig(
        {
            'video': {
                'archiver': f'/usr/bin/{ArchiverType}',
            }
        }
    )
    Archiver = createVideoArchiver(Config)
    assert isinstance(Archiver, ExpectedArchiver)


def test_archive(
        fs,
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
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
            DefaultConfig, ArchivedTrack, Archiver, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.flac'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_archive_disc(
        fs,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
):
    """Test that basic archiving of a disc works."""

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
    )
    ArchivedFile = Archiver.archiveDisc(
        DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert str(ArchivedFile) == str(ExpectedArchivedFile)
    assert ArchivedFile.exists()
    assert ArchivedFile.suffix == '.flac'

    ExpectedTagfile = common.getExpectedAudioTagDiscPath(
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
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
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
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
            DefaultConfig, ArchivedTrack, Archiver, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.wav'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_archive_disc_lossy(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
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
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.wav'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedTagfile = common.getExpectedAudioTagDiscPath(
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
    )

    ArchivedFile = Archiver.archiveDisc(
        DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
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
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    # Make some ripped tracks exist.
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Archiver.getArchivedPath(Track, ArchiveTranscoder)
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
            DefaultConfig, ArchivedTrack, Archiver, ArchiveTranscoder
        )

        assert ExpectedArchivedFile.suffix == '.flac'
        assert str(ArchivedPath) ==  str(ExpectedArchivedFile)
        assert ExpectedArchivedFile.exists()


def test_rearchive_disc(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
):
    """Test that archiving an existing file works.

    """
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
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
        DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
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
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    # Make all ripped tracks exist.
    for Track in CDTracks:
        ArchivedPath = Archiver.getArchivedPath(Track, ArchiveTranscoder)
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
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
        PatchedDefaultTranscodeSubprocess,
        PatchedDefaultTagSubprocess,
):
    """Test that choosing not to rearchive does not generate a new archive."""
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    ExpectedArchivedFile = common.getExpectedAudioArchivedDiscPath(
        DefaultConfig, DefaultCD, Archiver, ArchiveTranscoder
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
        DefaultCD, Path('/tmp'), ArchiveTranscoder, Tagger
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

    assert Archiver.getFileExtension(ArchiveTranscoder) == ExpectedExt


def test_bd_dd_archive(
        fs,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that basic video archiving works."""

    DefaultDDConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/dd',
                'archive_transcoder': '/usr/bin/ln',
            }
        }
    )

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ArchivePath = Path(DefaultDDConfig.getVideoArchiveDir())

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, DefaultBD, Archiver, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.isx'

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedDiscs) == 1
    for ArchivedDisc, ArchivedFile in ArchivedDiscs:
        assert str(ArchivedFile) == str(ExpectedArchivedFile)
        assert ArchivedFile.exists()


def test_bd_dd_rearchive(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that archiving an existing file works.

    """

    DefaultDDConfig = ToolConfig({'video': {'archiver': '/usr/bin/dd'}})

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, DefaultBD, Archiver, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.isx'

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedDiscs) == 1
    for ArchivedDisc, ArchivedFile in ArchivedDiscs:
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()


def test_bd_dd_rearchive_no(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that choosing not to rearchive does not generate a new archive."""

    DefaultDDConfig = ToolConfig({'video': {'archiver': '/usr/bin/dd'}})

    Archiver = DDArchiver(DefaultDDConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultDDConfig)
    Tagger = NullVideoTagger(DefaultDDConfig)

    ExpectedArchivedFile = common.getExpectedVideoDDArchivedPath(
        DefaultDDConfig, DefaultBD, Archiver, ArchiveTranscoder
    )

    assert ExpectedArchivedFile.suffix == '.isx'

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert not ArchivedDiscs


@pytest.mark.parametrize('ArchiveMode', ['iso', 'directory'])
def test_bd_makemkvcon_archive(
        fs,
        ArchiveMode,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        PatchedDefaultBDMakeMKVConArchiveSubprocess,
):
    """Test that basic video archiving works."""

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': '/usr/bin/ln',
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ArchivePath = Path(DefaultMakeMKVConConfig.getVideoArchiveDir())

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        DefaultBD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedDiscs) == 1
    for ArchivedDisc, ArchivedPath in ArchivedDiscs:
        assert ArchivedPath == ExpectedArchivedFile
        assert ArchivedPath.exists()

        if ArchiveMode == 'iso':
            assert ArchivedPath.suffix == '.iso'
            assert ArchivedPath.is_file()
        else:
            assert ArchiveMode == 'directory'
            assert ArchivedPath.suffix != '.iso'
            assert ArchivedPath.is_dir()


@pytest.mark.parametrize('ArchiveMode', ['iso', 'directory'])
def test_bd_makemkvcon_rearchive(
        fs,
        ArchiveMode,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDMakeMKVConArchiveSubprocess,
):
    """Test that archiving an existing file works.

    """

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': '/usr/bin/ln',
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        DefaultBD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    if ArchiveMode == 'iso':
        ExpectedArchivedFile.touch()
    else:
        ExpectedArchivedFile.mkdir()

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )

    assert len(ArchivedDiscs) == 1
    for ArchivedDisc, ArchivedFile in ArchivedDiscs:
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()

        if ArchiveMode == 'iso':
            assert ExpectedArchivedFile.suffix == '.iso'
            assert ExpectedArchivedFile.is_file()
        else:
            assert ArchiveMode == 'directory'
            assert ExpectedArchivedFile.suffix != '.iso'
            assert ExpectedArchivedFile.is_dir()


@pytest.mark.parametrize('ArchiveMode', ['iso', 'directory'])
def test_bd_makemkvcon_rearchive_no(
        fs,
        ArchiveMode,
        monkeypatch,
        ToolConfig,
        DefaultBDDrive,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDMakeMKVConArchiveSubprocess,
):
    """Test that choosing not to rearchive does not generate a new archive."""

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'archive_transcoder': '/usr/bin/ln',
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ArchiveTranscoder = LinkVideoTranscoder(DefaultMakeMKVConConfig)
    Tagger = NullVideoTagger(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = common.getExpectedVideoMakeMKVConArchivedPath(
        DefaultMakeMKVConConfig,
        DefaultBD,
        ArchiveMode,
        ArchiveTranscoder,
    )

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    if ArchiveMode == 'iso':
        ExpectedArchivedFile.touch()
    else:
        ExpectedArchivedFile.mkdir()

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedDiscs = Archiver.archive(
        DefaultBDDrive, DefaultBD, Path('/tmp'), ArchiveTranscoder, Tagger
    )
    assert not ArchivedDiscs

    assert ExpectedArchivedFile.exists()

    if ArchiveMode == 'iso':
        assert ExpectedArchivedFile.suffix == '.iso'
        assert ExpectedArchivedFile.is_file()
    else:
        assert ArchiveMode == 'directory'
        assert ExpectedArchivedFile.suffix != '.iso'
        assert ExpectedArchivedFile.is_dir()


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
        for ArchiveMode in ['iso', 'directory']:
            ArchiverConfig = ToolConfig(
                {
                    'video': {
                        'archive_mode': ArchiveMode,
                    }
                }
            )
            if ArchiveMode == 'iso':
                ExpectedExt = '.iso'
            else:
                ExpectedExt = ''

            Archiver = createVideoArchiverFromType(ArchiverConfig, ArchiverType)
            ArchiveTranscoder = createVideoTranscoderFromType(
                ArchiverConfig, ArchiveTranscoderType, '/some/exe'
            )
            assert Archiver.getFileExtension(ArchiveTranscoder) == ExpectedExt
    else:
        ArchiverConfig = ToolConfig(
            {
                'audio': {
                    'archive_mode': 'iso',
                }
            }
        )
        Archiver = createVideoArchiverFromType(ArchiverConfig, ArchiverType)
        ArchiveTranscoder = createVideoTranscoderFromType(
            ArchiverConfig, ArchiveTranscoderType, '/some/exe'
        )

        ExpectedExt = '.isx'
        assert Archiver.getFileExtension(ArchiveTranscoder) == ExpectedExt
