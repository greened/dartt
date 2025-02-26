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

from importlib.metadata import version
import itertools
from pathlib import Path
import sh
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.archiver import CDParanoiaArchiver
import dartt.transcoder as transcoder
import dartt.utils as utils

def getExpectedCue(CD: audiocd.AudioCD, ExpectedArchivedFile: Path):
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
        ExpectedCue += f"""  TRACK {Track.Number:0>2} AUDIO
    TITLE "{Track.Title}"
    PERFORMER "{Track.Artist}"
    INDEX "{Minutes:0>2}:{Seconds:0>2}:{Frames:0>2}"
"""

    return ExpectedCue


def test_archive(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
    MetaFlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        Archiver = CDParanoiaArchiver(Config)

        ArchivePath = Path(Config.getAudioArchiveDir())

        ExpectedArchivedFile = Archiver.getArchivedPath(CD)

        assert ExpectedArchivedFile.suffix == '.flac'

        CueFile = ExpectedArchivedFile.with_suffix('.cue')

        ExpectedTagfile = (ExpectedArchivedFile.parent /
                           f'{utils.sanitizeFilename(CD.getTitle())}.tags')

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.runDiscAtOnce(CD, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags)
                          if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Name, 'password')))

        Tags = {}
        ArchivedFile = Archiver.archive(CD)
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()

        ExpectedCue = getExpectedCue(CD, ExpectedArchivedFile)

        assert CueFile.exists()

        with open(CueFile, 'r') as Cue:
            CueText = Cue.read()

            assert CueText == ExpectedCue


def test_archive_lossy(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
    MetaFlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))
        M.setattr(
            'dartt.transcoder.FlacTranscoder.isLossless', lambda Trans: False
        )

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        Archiver = CDParanoiaArchiver(Config)

        ArchivePath = Path(Config.getAudioArchiveDir())

        ExpectedArchivedFile = Archiver.getArchivedPath(CD)

        assert ExpectedArchivedFile.suffix == '.wav'

        CueFile = ExpectedArchivedFile.with_suffix('.cue')

        ExpectedTagfile = (ExpectedArchivedFile.parent /
                           f'{utils.sanitizeFilename(CD.getTitle())}.tags')

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.runDiscAtOnce(CD, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags)
                          if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Name, 'password')))

        Tags = {}
        ArchivedFile = Archiver.archive(CD)
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()

        ExpectedCue = getExpectedCue(CD, ExpectedArchivedFile)

        assert CueFile.exists()

        with open(CueFile, 'r') as Cue:
            CueText = Cue.read()

            assert CueText == ExpectedCue


def test_rearchive(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
    MetaFlacCommandFactory: Callable,
    inputSequenceFactory,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()
    MetaFlacCommand = MetaFlacCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        Archiver = CDParanoiaArchiver(Config)

        ExpectedArchivedFile = Archiver.getArchivedPath(CD)

        assert ExpectedArchivedFile.suffix == '.flac'

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.runDiscAtOnce(CD, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags)
                          if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Name, 'password')))

        CueFile = ExpectedArchivedFile.with_suffix('.cue')

        ExpectedCue = getExpectedCue(CD, ExpectedArchivedFile)

        # Make the archive exit.
        ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
        ExpectedArchivedFile.touch()
        CueFile.touch()

        # Say that we want to re-archive existing discs.
        Input = inputSequenceFactory(['y'])

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        Tags = {}
        ArchivedFile = Archiver.archive(CD)
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()

        ExpectedCue = getExpectedCue(CD, ExpectedArchivedFile)

        assert CueFile.exists()

        with open(CueFile, 'r') as Cue:
            CueText = Cue.read()

            assert CueText == ExpectedCue


def test_rearchive_no(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    inputSequenceFactory,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        Archiver = CDParanoiaArchiver(Config)

        ExpectedArchivedFile = Archiver.getArchivedPath(CD)

        assert ExpectedArchivedFile.suffix == '.flac'

        M.setattr(
            'subprocess.run',
            lambda Args: (commandFactory(Name, 'password')))

        CueFile = ExpectedArchivedFile.with_suffix('.cue')

        # Make the archive exit.
        ExpectedArchivedFile.parent.mkdir(parents=True, exist_ok=True)
        ExpectedArchivedFile.touch()
        CueFile.touch()

        # Say that we want to skip re-archiving existing discs.
        Input = inputSequenceFactory(['n'])

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        ArchivedFile = Archiver.archive(CD)
        assert ArchivedFile == ExpectedArchivedFile
        assert ArchivedFile.exists()
        assert CueFile.exists()

        assert ArchivedFile.stat().st_size == 0
        assert CueFile.stat().st_size == 0
