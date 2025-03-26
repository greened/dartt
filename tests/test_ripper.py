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
from typing import Any, Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
import dartt.utils as utils

from . import  common


def test_rip(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    Ripper = CDParanoiaRipper(DefaultConfig)

    RipPath = Path(DefaultConfig.getAudioArchiveDir())

    CDTracks =  DefaultCD.getTrackInfo()

    RippedTracks = Ripper.rip(DefaultCD)

    assert len(RippedTracks) == len(CDTracks)

    for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
        ExpectedPath = (
            Path(DefaultConfig.getAudioArchiveDir()) /
            f'{utils.sanitizeFilename(CDTrack.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(CDTrack.Disc.Title)}' /
            (f'{CDTrack.Number:>02}. ' +
             f'{utils.sanitizeFilename(CDTrack.Title)}.wav')
        )

        assert Ripper.getArchivedPath(RippedTrack) == ExpectedPath
        assert Ripper.getArchivedPath(RippedTrack).exists()
        assert RippedTrack.Number == CDTrack.Number
        assert RippedTrack.Title ==  CDTrack.Title
        assert RippedTrack.Artist == CDTrack.Artist


def test_rerip(
        tmp_path,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    Ripper = CDParanoiaRipper(DefaultConfig)

    # Make some ripped tracks exist.
    CDTracks =  DefaultCD.getTrackInfo()
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Ripper.getArchivedPath(Track)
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

    RippedTracks = Ripper.rip(DefaultCD)

    assert len(RippedTracks) == len(CDTracks) // 2

    for RippedTrack in RippedTracks:
        ExpectedPath = Ripper.getArchivedPath(RippedTrack)
        assert ExpectedPath.exists()


def test_rerip_none(
        tmp_path,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    Ripper = CDParanoiaRipper(DefaultConfig)

    RipPath = Path(DefaultConfig.getAudioArchiveDir())

    # Make some ripped tracks exist.
    CDTracks =  DefaultCD.getTrackInfo()
    for Track in CDTracks:
        RippedPath = Ripper.getArchivedPath(Track)
        RippedPath.parent.mkdir(parents=True, exist_ok=True)
        RippedPath.touch()

    # Say that we want to skip ripping existing tracks.
    Input = InputSequenceFactory(
        [response for response in itertools.repeat('n', len(CDTracks))]
    )

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    RippedTracks = Ripper.rip(DefaultCD)

    assert len(RippedTracks) == 0


def test_rip_multiple_media(
        tmp_path,
        DefaultConfig,
        DiscIDFactory: Callable,
        DefaultMusicBrainz,
        PatchedMusicBrainzFactory: Callable,
        PatchedDefaultRipSubprocess,
        PatchedDiscIDFactory,
):
    PatchedMusicBrainzFactory(common.MockMusicBrainz().infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')
    PatchedDiscIDFactory(DiscIDIncludeOptional=True, DiscIDID=DiscID.id)

    CD = audiocd.AudioCD(DiscID, DefaultMusicBrainz)
    CDTracks =  CD.getTrackInfo()

    Ripper = CDParanoiaRipper(DefaultConfig)

    RipPath = Path(DefaultConfig.getAudioArchiveDir())

    RippedTracks = Ripper.rip(CD)

    assert len(RippedTracks) == len(CDTracks)

    for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
        print(f'NumTitle: {CDTrack.Disc.DiscNumTitle}')
        ExpectedPath = (
            Path(DefaultConfig.getAudioArchiveDir()) /
            utils.sanitizeFilename(CDTrack.Disc.Artists[0]) /
            utils.sanitizeFilename(CDTrack.Disc.Title) /
            CDTrack.Disc.DiscNumTitle /
            (f'{CDTrack.Number:>02}. ' +
             f'{utils.sanitizeFilename(CDTrack.Title)}.wav')
        )

        assert Ripper.getArchivedPath(RippedTrack) == ExpectedPath
        assert Ripper.getArchivedPath(RippedTrack).exists()
        assert RippedTrack.Number == CDTrack.Number
        assert RippedTrack.Title ==  CDTrack.Title
        assert RippedTrack.Artist == CDTrack.Artist


def test_rip_extra_args(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    RipperArgs = ['-f']
    DefaultConfig['audio']['ripper_args'] = RipperArgs

    CDTracks =  DefaultCD.getTrackInfo()

    Ripper = CDParanoiaRipper(DefaultConfig)

    RipPath = Path(DefaultConfig.getAudioArchiveDir())

    RippedTracks = Ripper.rip(DefaultCD)

    assert len(RippedTracks) == len(CDTracks)

    for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
        ExpectedPath = (
            Path(DefaultConfig.getAudioArchiveDir()) /
            f'{utils.sanitizeFilename(CDTrack.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(CDTrack.Disc.Title)}' /
            (f'{CDTrack.Number:>02}. ' +
             f'{utils.sanitizeFilename(CDTrack.Title)}.aiff')
        )

        assert Ripper.getArchivedPath(RippedTrack) == ExpectedPath
        assert Ripper.getArchivedPath(RippedTrack).exists()
        assert RippedTrack.Number == CDTrack.Number
        assert RippedTrack.Title ==  CDTrack.Title
        assert RippedTrack.Artist == CDTrack.Artist


def test_rerip_extra_args(
        tmp_path,
        monkeypatch,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
        InputSequenceFactory,
):
    RipperArgs = ['-f']
    DefaultConfig['audio']['ripper_args'] = RipperArgs

    CDTracks =  DefaultCD.getTrackInfo()

    Ripper = CDParanoiaRipper(DefaultConfig)

    RipPath = Path(DefaultConfig.getAudioArchiveDir())

    # Make some ripped tracks exist.
    for Track in CDTracks:
        if Track.Number % 2 == 0:
            ArchivedPath = Ripper.getArchivedPath(Track)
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

    RippedTracks = Ripper.rip(DefaultCD)

    assert len(RippedTracks) == len(CDTracks) // 2

    for RippedTrack in RippedTracks:
        ExpectedPath = Ripper.getArchivedPath(RippedTrack).with_suffix('.aiff')
        assert ExpectedPath.exists()
