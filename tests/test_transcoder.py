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

from pathlib import Path
import pytest
import sh
from typing import Any, Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
from dartt.transcoder import FlacTranscoder
import dartt.utils as utils

from . import common


def test_transcode(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTranscodeSubprocess,
):
    CDTracks =  DefaultCD.getTrackInfo()
    Ripper = CDParanoiaRipper(DefaultConfig)
    TranscodeDir = Path(DefaultConfig.getAudioTranscodeDir())
    AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
    Transcoder = FlacTranscoder(DefaultConfig)

    Ripper.rip(DefaultCD)
    for Track in AudioTracks:
        RippedPath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.transcode(RippedPath, Track)
        ExpectedInput = RippedPath
        ExpectedOutput = (
            Path(DefaultConfig.getAudioTranscodeDir()) /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}' /
            (f'{Track.Number:>02}. ' +
             f'{utils.sanitizeFilename(Track.Title)}.flac')
        )

        assert ExpectedInput.parent != ExpectedOutput.parent
        assert ExpectedInput.exists()
        assert ExpectedOutput.exists()


def test_transcode_multiple_media(
        tmp_path,
        DefaultConfig,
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
    CDTracks =  CD.getTrackInfo()
    Ripper = CDParanoiaRipper(DefaultConfig)
    TranscodeDir = Path(DefaultConfig.getAudioTranscodeDir())
    AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
    Transcoder = FlacTranscoder(DefaultConfig)

    for Track in AudioTracks:
        RippedPath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.transcode(RippedPath, Track)
        ExpectedInput = RippedPath
        ExpectedOutput = (
            Path(DefaultConfig.getAudioTranscodeDir()) /
            f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
            f'{utils.sanitizeFilename(Track.Disc.Title)}' / 'Disc 2' /
            (f'{Track.Number:>02}. ' +
             f'{utils.sanitizeFilename(Track.Title)}.flac')
        )

        assert ExpectedInput.parent != ExpectedOutput.parent
        assert ExpectedInput.exists()
        assert ExpectedOutput.exists()
