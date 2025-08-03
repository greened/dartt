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

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.archiver import CDParanoiaArchiver, DDArchiver, MakeMKVConArchiver
import dartt.transcoder as transcoder
import dartt.utils as utils

from . import common


def getExpectedCue(CD: audiocd.AudioCD, ExpectedArchivedFile: Path):
    """Generate an expected cue file contents string.

    :param CD: An AudioCD being processed.
    :param ExpectedArchivedFile: The expected archive file name.

    :returns: A string of the cue file contents.
    """
    from importlib.metadata import version

    CDTracks =  CD.getTrackInfo()

    DiscPerformer = ' '.join(CD.getDiscInfo().Artists)
    DiscTitle = CD.getTitle()
    if CD.hasNum():
        DiscTitle += f'Disc {CD.getNum()} - {CD.getNumTitle()}'

    ExpectedCue = f"""REM DISCID {CD.getDiscID().id}
REM COMMENT "dartt {version("dartt")}"
CATALOG {CD.getDiscID().mcn}
PERFORMER "{DiscPerformer}"
TITLE "{CD.getTitle()}"
FILE "{ExpectedArchivedFile}" WAVE
"""

    assert len(CDTracks) == len(CD.getDiscInfo().Offsets)

    FramesPerSecond = 75
    for Track, Offset in zip(CDTracks, CD.getDiscInfo().Offsets):
        Frames = Offset % FramesPerSecond
        Seconds = Offset // FramesPerSecond
        Minutes = Seconds // 60
        Seconds = Seconds % 60

        ExpectedCue += f"""  TRACK {Track.Number:0>2} AUDIO
    TITLE "{Track.Title}"
    PERFORMER "{Track.Artist}"
    INDEX "{Minutes:0>2}:{Seconds:0>2}:{Frames:0>2}"
"""

    return ExpectedCue


@pytest.fixture
def ArchiveSubprocessMapFactory(
        CDParanoiaSubprocessMapFactory,
        FlacSubprocessMapFactory,
        MetaFlacSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param CDParamoiaSubprocessMapFactory: Factory for cdparanoia subprocess map
    :param FlacSubprocessMapFactory: Factory for flac subprocess map
    :param MetaFlacSubprocessMapFactory: Factory for metaflac subprocess map
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockMetaFlacSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param CDParanoiaFactoryArg: Constructor argument for cdparanoia.
        :param FlacFactoryArg: Constructor argument for flac
        :param MetaFlacFactoryArg: Constructor argument for metaflac
        :returns: A comamnd map for transcoder tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    CDParanoiaSubprocessMapFactory,
                    FlacSubprocessMapFactory,
                    MetaFlacSubprocessMapFactory,
                ],
                [CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg],
        ):
            Map = Factory(FactoryArg)
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        ArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockCDParanoiaSubprocessConstructorArg,
        common.MockFlacSubprocessConstructorArg,
        common.MockMetaFlacSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param ArchiveSubprocessMapFactory: Factory to create command map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            CDParanoiaFactoryArg: common.MockCDParanoiaSubprocessConstructorArg,
            FlacFactoryArg: common.MockFlacSubprocessConstructorArg,
            MetaFlacFactoryArg: common.MockFlacSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param CDParanoiaFactoryArg: Constructor args for cdparanoia.
        :param FlacFactoryArg: Constructor args for flac.
        :param MetaFlacFactoryArg: Constructor args for metaflac.
        :returns: The command map.

        """
        Map = ArchiveSubprocessMapFactory(
            CDParanoiaFactoryArg, FlacFactoryArg, MetaFlacFactoryArg,
        )
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultArchiveSubprocess(
        PatchedArchiveSubprocessFactory,
        DefaultDiscID,
        DefaultCD,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for archiver tests.
    :param DefaultCD: Default AudioCD object for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedArchiveSubprocessFactory(

        CDParanoiaFactoryArg=DefaultDiscID.tracks,
        FlacFactoryArg=[],
        MetaFlacFactoryArg=[
            {
                'CUESHEET': getExpectedCue(
                    DefaultCD,
                    (
                        Path(DefaultConfig['audio']['archive_output_dir']) /
                        utils.sanitizeFilename(DefaultCD.getArtists()[0]) /
                        utils.sanitizeFilename(DefaultCD.getTitle())
                    ),
                ),
            },
        ],
    )


@pytest.fixture
def BDDDArchiveSubprocessMapFactory(
        DDSubprocessMapFactory,
        BlockdevSubprocessMapFactory,
) -> Callable[
    [
        common.MockDDSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param DDSubprocessMapFactory: Factory for dd subprocess map
    :param BlockdevSubprocessMapfactory: Factory for blockdev MockCommand.
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param DDFactoryArg: Constructor argument for dd.
        :returns: A comamnd map for archiver tests.

        """
        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    DDSubprocessMapFactory,
                    BlockdevSubprocessMapFactory,
                ],
                [
                    DDFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDDDArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        BDDDArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockDDSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BDDDArchiveSubprocessMapFactory: Factory to create command map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            DDFactoryArg: common.MockDDSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param DDFactoryArg: Constructor args for dd.
        :returns: The command map.

        """
        Map = BDDDArchiveSubprocessMapFactory(DDFactoryArg)
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultBDDDArchiveSubprocess(
        PatchedBDDDArchiveSubprocessFactory,
        DefaultBDTree,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for archiver tests.
    :param DefaultCD: Default AudioCD object for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDDDArchiveSubprocessFactory(DDFactoryArg=DefaultBDTree)


@pytest.fixture
def BDMakeMKVConArchiveSubprocessMapFactory(
        MakeMKVConSubprocessMapFactory,
        XorrisofsSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to create a command map for archive tests.

    :param MakeMKVConSubprocessMapFactory: Factory for makemkvcon subprocess map
    :param XorrisofsSubprocessMapFactory: Factory for xorrisofs subprocess map
    :returns: A command dictionary.

    """
    def makeSubprocessMapFactory(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
    ):
        """Generate a command map for transcoder tests.

        :param MakeMKVConFactoryArg: Constructor argument for dd.
        :returns: A comamnd map for archiver tests.

        """

        Result = dict()
        for Factory, FactoryArg in zip(
                [
                    MakeMKVConSubprocessMapFactory,
                    XorrisofsSubprocessMapFactory,
                ],
                [
                    MakeMKVConFactoryArg,
                    None,
                ],
        ):
            Map = Factory(FactoryArg) if FactoryArg else Factory()
            Result.update(Map)
        return Result

    return makeSubprocessMapFactory


@pytest.fixture
def PatchedBDMakeMKVConArchiveSubprocessFactory(
        PatchedSubprocessFactory,
        BDMakeMKVConArchiveSubprocessMapFactory,
) -> Callable[
    [
        common.MockMakeMKVConSubprocessConstructorArg,
    ],
    Dict[str, common.MockSubprocess]
]:
    """Return a factory to patch subprocess.run for archiver tests.

    :param PatchedSubprocessFactory: Factory to patch subprocess.run.
    :param BDMakeMKVConArchiveSubprocessMapFactory: Factory to create command
           map.

    :returns: A factory to patch subprocess.run for archiver tests.

    """
    def makeCombinedSubprocess(
            MakeMKVConFactoryArg: common.MockMakeMKVConSubprocessConstructorArg,
    ) -> Dict[str, common.MockSubprocess]:
        """Patch subprocess.run for archiver tests.

        :param MakeMKVConFactoryArg: Constructor args for dd.
        :returns: The command map.

        """
        Map = BDMakeMKVConArchiveSubprocessMapFactory(MakeMKVConFactoryArg)
        PatchedSubprocessFactory(Map)
        return Map

    return makeCombinedSubprocess


@pytest.fixture
def PatchedDefaultBDMakeMKVConArchiveSubprocess(
        PatchedBDMakeMKVConArchiveSubprocessFactory,
        DefaultBDTree,
        DefaultConfig,
) -> Dict[str, common.MockSubprocess]:
    """Patch subprocess.run for archiver tests using defaults.

    :param PatchedArchiverSubprocessFactory: Patcher.
    :param DefaultDiscID: Default track info for archiver tests.
    :param DefaultCD: Default AudioCD object for archiver tests.
    :param DefaultConfig: Default Config for archiver tests.
    :returns: The command map.

    """
    return PatchedBDMakeMKVConArchiveSubprocessFactory(
        MakeMKVConFactoryArg=DefaultBDTree
    )


def test_archive(
        fs,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
):
    """Test that basic archiving works."""
    Archiver = CDParanoiaArchiver(DefaultConfig)

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultCD)

    assert ExpectedArchivedFile.suffix == '.flac'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedTagfile = (ExpectedArchivedFile.parent /
                       f'{utils.sanitizeFilename(DefaultCD.getTitle())}.tags')

    Tags = {}
    ArchivedFile = Archiver.archive(DefaultCD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()

    ExpectedCue = getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_archive_lossy(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultArchiveSubprocess,
):
    """Test that archiving with a lossy transcoder results in archiving the
    ripped WAV file.

    """
    monkeypatch.setattr(
        'dartt.transcoder.FlacTranscoder.isLossless', lambda Trans: False
    )

    Archiver = CDParanoiaArchiver(DefaultConfig)

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultCD)

    assert ExpectedArchivedFile.suffix == '.wav'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedTagfile = (ExpectedArchivedFile.parent /
                       f'{utils.sanitizeFilename(DefaultCD.getTitle())}.tags')

    Tags = {}
    ArchivedFile = Archiver.archive(DefaultCD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()

    ExpectedCue = getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_rearchive(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
):
    """Test that archiving an existing file works.

    """
    Archiver = CDParanoiaArchiver(DefaultConfig)

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultCD)

    assert ExpectedArchivedFile.suffix == '.flac'

    CueFile = ExpectedArchivedFile.with_suffix('.cue')

    ExpectedCue = getExpectedCue(DefaultCD, ExpectedArchivedFile)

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

    Tags = {}
    ArchivedFile = Archiver.archive(DefaultCD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()

    ExpectedCue = getExpectedCue(DefaultCD, ExpectedArchivedFile)

    assert CueFile.exists()

    with open(CueFile, 'r') as Cue:
        CueText = Cue.read()

        assert CueText == ExpectedCue


def test_rearchive_no(
        fs,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        InputSequenceFactory,
        PatchedDefaultArchiveSubprocess,
):
    """Test that choosing not to rearchive does not generate a new archive."""
    Archiver = CDParanoiaArchiver(DefaultConfig)

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultCD)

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

    ArchivedFile = Archiver.archive(DefaultCD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()
    assert CueFile.exists()

    assert ArchivedFile.stat().st_size == 0
    assert CueFile.stat().st_size == 0


def test_bd_dd_archive(
        fs,
        ToolConfig,
        DefaultBD,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that basic video archiving works."""

    DefaultDDConfig = ToolConfig({'video': {'archiver': '/usr/bin/dd'}})

    Archiver = DDArchiver(DefaultDDConfig)

    ArchivePath = Path(DefaultDDConfig.getVideoArchiveDir())

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

    assert ExpectedArchivedFile.suffix == '.iso'

    ArchivedFile = Archiver.archive(DefaultBD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()


def test_bd_dd_rearchive(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that archiving an existing file works.

    """

    DefaultDDConfig = ToolConfig({'video': {'archiver': '/usr/bin/dd'}})

    Archiver = DDArchiver(DefaultDDConfig)

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

    assert ExpectedArchivedFile.suffix == '.iso'

    # Make the archive exist.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to re-archive existing discs.
    Input = InputSequenceFactory(['y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    Tags = {}
    ArchivedFile = Archiver.archive(DefaultBD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()


def test_bd_dd_rearchive_no(
        fs,
        monkeypatch,
        ToolConfig,
        DefaultBD,
        InputSequenceFactory,
        PatchedDefaultBDDDArchiveSubprocess,
):
    """Test that choosing not to rearchive does not generate a new archive."""

    DefaultDDConfig = ToolConfig({'video': {'archiver': '/usr/bin/dd'}})

    Archiver = DDArchiver(DefaultDDConfig)

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

    assert ExpectedArchivedFile.suffix == '.iso'

    # Make the archive exit.
    ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
    ExpectedArchivedFile.touch()

    # Say that we want to skip re-archiving existing discs.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    ArchivedFile = Archiver.archive(DefaultBD)


@pytest.mark.parametrize('ArchiveMode', ['iso', 'directory'])
def test_bd_makemkvcon_archive(
        fs,
        ArchiveMode,
        ToolConfig,
        DefaultBD,
        PatchedDefaultBDMakeMKVConArchiveSubprocess,
):
    """Test that basic video archiving works."""

    DefaultMakeMKVConConfig = ToolConfig(
        {
            'video': {
                'archiver': '/usr/bin/makemkvcon',
                'archive_mode': ArchiveMode,
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)

    ArchivePath = Path(DefaultMakeMKVConConfig.getVideoArchiveDir())

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

    ArchivedFile = Archiver.archive(DefaultBD)
    assert ArchivedFile == ExpectedArchivedFile
    assert ArchivedFile.exists()

    if ArchiveMode == 'iso':
        assert ArchivedFile.suffix == '.iso'
        assert ArchivedFile.is_file()
    else:
        assert ArchiveMode == 'directory'
        assert ArchivedFile.suffix != '.iso'
        assert ArchivedFile.is_dir()


@pytest.mark.parametrize('ArchiveMode', ['iso', 'directory'])
def test_bd_makemkvcon_rearchive(
        fs,
        ArchiveMode,
        monkeypatch,
        ToolConfig,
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
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)
    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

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

    Tags = {}
    ArchivedFile = Archiver.archive(DefaultBD)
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
                'xorrisofs': '/usr/bin/xorrisofs',
            }
        }
    )

    Archiver = MakeMKVConArchiver(DefaultMakeMKVConConfig)

    ExpectedArchivedFile = Archiver.getArchivedPath(DefaultBD)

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

    ArchivedFile = Archiver.archive(DefaultBD)
    assert not ArchivedFile
    assert ExpectedArchivedFile.exists()

    if ArchiveMode == 'iso':
        assert ExpectedArchivedFile.suffix == '.iso'
        assert ExpectedArchivedFile.is_file()
    else:
        assert ArchiveMode == 'directory'
        assert ExpectedArchivedFile.suffix != '.iso'
        assert ExpectedArchivedFile.is_dir()
