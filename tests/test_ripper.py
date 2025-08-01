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
from dartt.ripper import CDParanoiaRipper, DDRipper
import dartt.utils as utils

from . import  common


def test_rip(
        fs,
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
        fs,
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
        fs,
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
        fs,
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
        fs,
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
        fs,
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


@pytest.mark.parametrize(
    'Separator, Tag, ExpectedName, ExpectedSeason',
    [
        ('-', 'Season 1', 'Fake BD', 'Season 1'),
        (';', 'season 1', 'Fake BD', 'season 1'),
        (':', 'Season 1', 'Fake BD', 'Season 1'),
        (':', 'The Beginning', 'Fake BD : The Beginning', None),
        ('%', 'Season 1', 'Fake BD % Season 1', None)
    ]
)
def test_bd_dd_rip(
        Separator,
        Tag,
        ExpectedName,
        ExpectedSeason,
        fs,
        DefaultDDConfig,
        BDTreeFactory,
        BDFactory,
        PatchedBDDDRipSubprocessFactory,
):
    BDTree = BDTreeFactory(NoXML=False, SepChar=Separator, Suffix=Tag)

    PatchedBDDDRipSubprocessFactory(BDTree)

    Ripper = DDRipper(DefaultDDConfig)

    RipPath = Path(DefaultDDConfig.getVideoArchiveDir())

    BD = BDFactory(BDTree)

    RippedDisc = Ripper.rip(BD)

    assert RippedDisc

    Name, Season = BD.getNameAndSeason()
    Num = BD.getNum()

    if Season:
        ExpectedPath = (
            Path(DefaultDDConfig.getVideoArchiveDir()) /
            f'{utils.sanitizeFilename(Name)}' /
            f'{utils.sanitizeFilename(Season)}' /
            f'Disc {Num}.iso'
        )
    else:
        ExpectedPath = (
            Path(DefaultDDConfig.getVideoArchiveDir()) /
            f'{utils.sanitizeFilename(Name)}' /
            f'Disc {Num}.iso'
        )

    assert str(Ripper.getArchivedPath(BD)) == str(ExpectedPath)
    assert Ripper.getArchivedPath(BD).exists()


def test_bd_dd_rerip(
        fs,
        monkeypatch,
        DefaultDDConfig,
        DefaultBD,
        DefaultBDTree,
        PatchedDefaultBDDDRipSubprocess,
        InputSequenceFactory,
        PatchedBDDDRipSubprocessFactory,
):
    PatchedBDDDRipSubprocessFactory(DefaultBDTree)

    Ripper = DDRipper(DefaultDDConfig)

    RipPath = Path(DefaultDDConfig.getVideoArchiveDir())

    RippedDisc = Ripper.rip(DefaultBD)

    assert RippedDisc

    Name, Season = DefaultBD.getNameAndSeason()
    Num = DefaultBD.getNum()

    ExpectedPath = (
        Path(DefaultDDConfig.getVideoArchiveDir()) /
        f'{utils.sanitizeFilename(Name)}' /
        f'{utils.sanitizeFilename(Season)}' /
        f'Disc {Num}.iso'
    )

    # Make the rip exist.
    ExpectedPath.touch()

    # Say that we want to skip ripping.
    Input = InputSequenceFactory(['n'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    monkeypatch.setattr('builtins.input', genInput)

    Ripped = Ripper.rip(DefaultBD)

    assert not Ripped
