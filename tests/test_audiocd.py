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

import discid
from pathlib import Path
import tomllib
from typing import Callable

import dartt.audiocd  as audiocd
import dartt.config as config
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
import dartt.transcoder as transcoder

from . import common


def test_audiocd(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        MusicBrainzMock,
):
    assert DefaultCD.getTitle() == MusicBrainzMock.releaseTitle()
    assert DefaultCD.getArtists() == MusicBrainzMock.releaseArtists()
    for Track, MBTrack in zip(
            DefaultCD.getTrackInfo(), MusicBrainzMock.releaseTracks()
    ):
        assert Track.Number == MBTrack['number']
        assert Track.Title == MBTrack['recording']['title']
        assert Track.Artist == MBTrack['recording']['artist-credit-phrase']


def test_audiocd_rip(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultCDParanoiaSubprocess,
):
    Ripper = CDParanoiaRipper(DefaultConfig)

    CDTracks =  DefaultCD.getTrackInfo()

    RippedTracks = DefaultCD.rip(DefaultConfig)

    assert len(RippedTracks) == len(CDTracks)

    for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
        ExpectedPath = Ripper.getArchivedPath(RippedTrack)
        assert ExpectedPath.exists()
        assert RippedTrack.Number == CDTrack.Number
        assert RippedTrack.Title ==  CDTrack.Title
        assert RippedTrack.Artist == CDTrack.Artist


def test_audiocd_transcode(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTranscodeSubprocess,
):
    CDTracks = DefaultCD.getTrackInfo()

    RippedTracks = DefaultCD.rip(DefaultConfig)
    assert len(RippedTracks) == len(CDTracks)

    TranscodedTracks = DefaultCD.transcode(DefaultConfig)
    assert len(TranscodedTracks) == len(CDTracks)

    Transcoder = transcoder.FlacTranscoder(DefaultConfig)

    for TranscodedTrack, CDTrack in zip(TranscodedTracks, CDTracks):
        ArchivedPath, TranscodedPath, AudioTrack = TranscodedTrack
        ExpectedPath = Transcoder.getTranscodedPath(AudioTrack)
        assert ExpectedPath.exists()


def test_audiocd_tag(
        tmp_path,
        DefaultConfig,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    CDTracks =  DefaultCD.getTrackInfo()

    RippedTracks = DefaultCD.rip(DefaultConfig)
    assert len(RippedTracks) == len(CDTracks)

    TranscodedTracks = DefaultCD.transcode(DefaultConfig)
    assert len(TranscodedTracks) == len(CDTracks)

    TaggedTracks = DefaultCD.tag(DefaultConfig)
    assert len(TaggedTracks) == len(CDTracks)

    import dartt.tagger as tagger

    for TaggedTrack, CDTrack in zip(TaggedTracks, CDTracks):
        TaggedPath, AudioTrack = TaggedTrack
        assert TaggedPath.exists()
        Tags = tagger.readTagFile(TaggedPath)
        assert Tags['TITLE'] == CDTrack.Title
        assert Tags['ALBUM'] == DefaultCD.getTitle()
        assert Tags['TRACKNUMBER'] == str(CDTrack.Number)
        assert Tags['ARTIST'] == CDTrack.Artist
        assert Tags['PERFORMER'] == CDTrack.Artist


def test_audiocd_dirs(
        tmp_path,
        DefaultConfig,
        DefaultCD,
):
    ExpectedDiscIDPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{DefaultCD._DiscInfo.Artists[0]}' /
        f'{DefaultCD._DiscInfo.Title}' / 'discid.toml'
    )

    ExpectedDiscInfoPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{DefaultCD._DiscInfo.Artists[0]}' /
        f'{DefaultCD._DiscInfo.Title}' / 'discinfo.toml'
    )

    print(f'DiscIDPath: {DefaultCD.getDiscIDPath(DefaultConfig)}')
    print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
    assert DefaultCD.getDiscIDPath(DefaultConfig) == ExpectedDiscIDPath

    print(f'DiscInfoPath: {DefaultCD.getDiscInfoPath(DefaultConfig)}')
    print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
    assert DefaultCD.getDiscInfoPath(DefaultConfig) == ExpectedDiscInfoPath


def test_audiocd_multiple_media_dirs(
        tmp_path,
        DefaultConfig,
        DiscIDFactory,
        PatchedMusicBrainzFactory: Callable,
):
    PatchedMusicBrainzFactory(common.MockMusicBrainz().infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')
    MBrainz = mb.MusicBrainz(DefaultConfig)
    CD = audiocd.AudioCD(DiscID, MBrainz)

    ExpectedDiscIDPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{CD._DiscInfo.Artists[0]}' /
        f'{CD._DiscInfo.Title}' / 'Multi Disc 2' / 'discid.toml'
    )

    ExpectedDiscInfoPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{CD._DiscInfo.Artists[0]}' /
        f'{CD._DiscInfo.Title}' / 'Multi Disc 2' / 'discinfo.toml'
    )

    print(f'DiscIDPath: {CD.getDiscIDPath(DefaultConfig)}')
    print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
    assert CD.getDiscIDPath(DefaultConfig) == ExpectedDiscIDPath

    print(f'DiscInfoPath: {CD.getDiscInfoPath(DefaultConfig)}')
    print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
    assert CD.getDiscInfoPath(DefaultConfig) == ExpectedDiscInfoPath


def test_audiocd_write_cue(
        tmp_path,
        DefaultConfig,
        DefaultCD,
):
    from importlib.metadata import version

    CDTracks =  DefaultCD.getTrackInfo()

    ArchivePath = Path(DefaultConfig.getAudioArchiveDir())
    AudioPath = ArchivePath / 'test.flac'
    CuePath = ArchivePath / 'test.cue'

    DiscPerformer = ' '.join(DefaultCD.getDiscInfo().Artists)
    DiscTitle = DefaultCD.getTitle()
    if DefaultCD.hasNum():
        DiscTitle += f'Disc {DefaultCD.DiscNum} - {DefaultCD.getNumTitle()}'

    ExpectedCue = f"""REM DISCID {DefaultCD.getDiscID().id}
REM COMMENT "dartt {version("dartt")}"
CATALOG {DefaultCD.getDiscID().mcn}
PERFORMER "{DiscPerformer}"
TITLE "{DiscTitle}"
FILE "{AudioPath}" WAVE
"""

    assert len(CDTracks) == len(DefaultCD.getDiscInfo().Offsets)

    FramesPerSecond = 75
    for Track, Offset in zip(CDTracks, DefaultCD.getDiscInfo().Offsets):
        Frames = Offset % FramesPerSecond
        Seconds = Offset // FramesPerSecond
        Minutes = Seconds // 60
        Seconds = Seconds % 60
        ExpectedCue += f"""  TRACK {Track.Number:0>2} AUDIO
    TITLE "{Track.Title}"
    PERFORMER "{Track.Artist}"
    INDEX "{Minutes:0>2}:{Seconds:0>2}:{Frames:0>2}"
"""

    DefaultCD.writeCue(CuePath, AudioPath)

    assert CuePath.exists()

    with open(CuePath, 'r') as CueFile:
        CueText = CueFile.read()

    assert CueText == ExpectedCue
