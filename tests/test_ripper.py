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
import sh
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper

def getArchivedPath(
    RipPath: Path, CD: disc.AudioDisc, CDTrack: disc.AudioTrack
):
    return (
        RipPath / f'{CD.getArtists()[0]}' / f'{CD.getTitle()}' /
        f'{CDTrack.Number:02}. {CDTrack.Title}.wav'
    )

def test_rip(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(
                ('sr0', '/dev/sr0'),
                ('sr0', '/dev/sr0'),
                'CD'
            )
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        Drive = optical.detectOpticalDrives(Config)[0]
        CD = audiocd.AudioCD(Drive, MBrainz)
        CDTracks =  CD.getTrackInfo()

        ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          commandFactory(Name, 'password')))


        RippedTracks = ripper.rip(CD)

        assert len(RippedTracks) == len(CDTracks)

        for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = getArchivedPath(RipPath, CD, CDTrack)
            assert RippedTrack.RippedPath == ExpectedPath
            assert RippedTrack.RippedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_rerip(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    inputSequenceFactory,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(
                ('sr0', '/dev/sr0'),
                ('sr0', '/dev/sr0'),
                'CD'
            )
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        Drive = optical.detectOpticalDrives(Config)[0]
        CD = audiocd.AudioCD(Drive, MBrainz)
        CDTracks =  CD.getTrackInfo()

        ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          commandFactory(Name, 'password')))

        # Make some ripped tracks exist.
        for Track in CDTracks:
            if Track.Number % 2 == 0:
                RippedPath = getArchivedPath(RipPath, CD, Track)
                RippedPath.parent.mkdir(parents=True, exist_ok=True)
                RippedPath.touch()

        # Say that we want to skip ripping existing tracks.
        Input = inputSequenceFactory(
            [response for response in itertools.repeat('n', len(CDTracks) // 2)]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        RippedTracks = ripper.rip(CD)

        assert len(RippedTracks) == len(CDTracks) // 2

        for RippedTrack in RippedTracks:
            ExpectedPath = getArchivedPath(RipPath, CD, RippedTrack)
            assert RippedTrack.RippedPath == ExpectedPath
            assert RippedTrack.RippedPath.exists()


def test_rerip_none(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    inputSequenceFactory,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(
                ('sr0', '/dev/sr0'),
                ('sr0', '/dev/sr0'),
                'CD'
            )
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        Drive = optical.detectOpticalDrives(Config)[0]
        CD = audiocd.AudioCD(Drive, MBrainz)
        CDTracks =  CD.getTrackInfo()

        ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          commandFactory(Name, 'password')))

        # Make some ripped tracks exist.
        for Track in CDTracks:
            RippedPath = getArchivedPath(RipPath, CD, Track)
            RippedPath.parent.mkdir(parents=True, exist_ok=True)
            RippedPath.touch()

        # Say that we want to skip ripping existing tracks.
        Input = inputSequenceFactory(
            [response for response in itertools.repeat('n', len(CDTracks))]
        )

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        RippedTracks = ripper.rip(CD)

        assert len(RippedTracks) == 0
