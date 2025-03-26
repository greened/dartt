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
from dartt.tagger import MetaFlacTagger, readTagFile
import dartt.utils as utils

from . import common


def test_tag(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    CDTracks =  DefaultCD.getTrackInfo()
    Ripper = CDParanoiaRipper(DefaultConfig)
    TranscodeDir = Path(DefaultConfig.getAudioTranscodeDir())
    AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
    Transcoder = FlacTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    for Track in AudioTracks:
        ArchivePath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.transcode(ArchivePath, Track)
        TagPath = Tagger.tag(ArchivePath, TranscodedPath, Track)
        ExpectedInput = TranscodedPath
        ExpectedTagfile = (ArchivePath.parent /
                           f'{utils.sanitizeFilename(Track.Title)}.tags')
        ExpectedTags = {
            'TITLE': f'{Track.Title}',
            'ALBUM': f'{Track.Disc.Title}',
            'TRACKNUMBER': f'{Track.Number}',
            'ARTIST': f'{Track.Artist}',
            'PERFORMER': f'{Track.Artist}',
        }

        assert ExpectedInput.exists()
        assert TagPath == ExpectedTagfile
        Tags = readTagFile(TagPath)
        assert Tags == ExpectedTags

        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()


def test_no_dup_tags(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    CDTracks =  DefaultCD.getTrackInfo()
    Ripper = CDParanoiaRipper(DefaultConfig)
    TranscodeDir = Path(DefaultConfig.getAudioTranscodeDir())
    AudioTracks = [Track for Track in map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)]
    Transcoder = FlacTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    TagPaths = []
    for Track in AudioTracks:
        ArchivePath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.transcode(ArchivePath, Track)
        TagPaths.append(Tagger.tag(ArchivePath, TranscodedPath, Track))
        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()

    # Tag again, verify we didn't add any tags and that we created the tag file.
    for Name, Command in PatchedDefaultTagSubprocess.items():
        Command.reset()

    NewTagPaths = []
    for Track in AudioTracks:
        ArchivePath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.getTranscodedPath(Track)
        NewTagPaths.append(Tagger.tag(ArchivePath, TranscodedPath, Track))
        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()

    assert NewTagPaths == TagPaths

    for TagPath, Track in zip(TagPaths, AudioTracks):
        assert TagPath.exists()
        Tags = readTagFile(TagPath)
        ExpectedTags = {
            'TITLE': f'{Track.Title}',
            'ALBUM': f'{Track.Disc.Title}',
            'TRACKNUMBER': f'{Track.Number}',
            'ARTIST': f'{Track.Artist}',
            'PERFORMER': f'{Track.Artist}',
        }
        assert Tags == ExpectedTags


def test_tag_disc(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    CDTracks =  DefaultCD.getTrackInfo()
    Ripper = CDParanoiaRipper(DefaultConfig)
    TranscodeDir = Path(DefaultConfig.getAudioTranscodeDir())
    AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)
    Transcoder = FlacTranscoder(DefaultConfig)
    Tagger = MetaFlacTagger(DefaultConfig)

    RippedTracks = Ripper.rip(DefaultCD)
    assert len(RippedTracks) == len(CDTracks)

    for Track in AudioTracks:
        ArchivePath = Ripper.getArchivedPath(Track)
        TranscodedPath = Transcoder.transcode(ArchivePath, Track)
        TagPath = Tagger.tag(ArchivePath, TranscodedPath, Track)
        ExpectedInput = TranscodedPath
        ExpectedTagfile = (ArchivePath.parent /
                               f'{utils.sanitizeFilename(Track.Title)}.tags')
        ExpectedTags = {
            'TITLE': f'{Track.Title}',
            'ALBUM': f'{Track.Disc.Title}',
            'TRACKNUMBER': f'{Track.Number}',
            'ARTIST': f'{Track.Artist}',
            'PERFORMER': f'{Track.Artist}',
        }

        assert ExpectedInput.exists()
        assert TagPath == ExpectedTagfile
        Tags = readTagFile(TagPath)
        assert Tags == ExpectedTags

        for Name, Command in PatchedDefaultTagSubprocess.items():
            Command.cycle()
