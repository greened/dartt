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
from tempfile import  TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, Sequence

from dartt.archiver import CDParanoiaArchiver
from dartt.cdparanoia import CDParanoia
import dartt.disc as disc
import dartt.musicbrainz as mb
from dartt.transcoder import FlacTranscoder
import dartt.utils as utils

from . import  common


def test_rip(
        fs,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultRipSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoia(
            DefaultConfig,
            DefaultConfig.getAudioArchiverCommand(),
            Path(TempDir),
        )
        RippedTracks = Ripper.rip(
            DefaultCD, [disc.AudioTrack(TrackInfo) for TrackInfo in CDTracks]
        )

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), RippedTrack
            )

            assert str(RippedPath) == str(ExpectedPath)
            assert RippedPath.exists()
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

    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    CDTracks =  DefaultCD.getTrackInfo()

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoia(
            DefaultConfig, DefaultConfig.getAudioRipperCommand(), Path(TempDir)
        )

        RippedTracks = Ripper.rip(
            DefaultCD, [disc.AudioTrack(TrackInfo) for TrackInfo in CDTracks]
        )

        assert len(RippedTracks) == len(CDTracks)

        for (RippedTrack, RippedPath), CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), RippedTrack, RipperArgs
            )

            assert RippedPath == ExpectedPath
            assert RippedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist
