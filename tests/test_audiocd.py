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
from tempfile import  TemporaryDirectory
import tomllib
from typing import Callable

from dartt.archiver import CDParanoiaArchiver
import dartt.audiocd  as audiocd
import dartt.config as config
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
from dartt.tagger import MetaFlacTagger, readTagFile
from dartt.transcoder import FlacTranscoder
import dartt.utils as utils

from . import common


def test_audiocd(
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
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultCDParanoiaSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        assert len(RippedTracks) == len(DefaultCD.getTrackInfo())

        for (RippedTrack, RippedPath), CDTrack in zip(
                RippedTracks, DefaultCD.getTrackInfo()
        ):
            ExpectedPath = common.getExpectedAudioRippedPath(
                DefaultConfig, Path(TempDir), RippedTrack
            )
            assert str(ExpectedPath) == str(RippedPath)
            assert ExpectedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_audiocd_transcode(
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTranscodeSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        for RippedTrack, RippedPath in RippedTracks:
            TranscodedPath = Transcoder.transcode(
                RippedTrack, RippedPath, Archiver, ArchiveTranscoder
            )

            ExpectedPath = common.getExpectedAudioTranscodedPath(
                DefaultConfig,
                RippedTrack,
                Archiver,
                ArchiveTranscoder,
                Transcoder
            )
            assert str(ExpectedPath) == str(TranscodedPath)
            assert ExpectedPath.exists()


def test_audiocd_tag(
        DefaultConfig,
        DefaultCDDrive,
        DefaultCD,
        PatchedDefaultTagSubprocess,
):
    Archiver = CDParanoiaArchiver(DefaultConfig)
    ArchiveTranscoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Transcoder = FlacTranscoder(DefaultConfig, '/usr/bin/flac')
    Tagger = MetaFlacTagger(DefaultConfig)

    with TemporaryDirectory() as TempDir:
        Ripper = CDParanoiaRipper(DefaultConfig, Path(TempDir))

        RippedTracks = Ripper.rip(
            DefaultCDDrive, DefaultCD, Archiver, ArchiveTranscoder
        )

        for RippedTrack, RippedPath in RippedTracks:
            TranscodedPath = Transcoder.transcode(
                RippedTrack, RippedPath,Archiver, ArchiveTranscoder
            )

            TaggedPath = Tagger.tag(
                RippedTrack, Archiver, ArchiveTranscoder, Transcoder
            )

            ExpectedPath = common.getExpectedAudioTagPath(
                DefaultConfig,
                RippedTrack,
                Archiver,
                ArchiveTranscoder,
            )
            assert str(ExpectedPath) == str(TaggedPath)
            assert ExpectedPath.exists()

            Tags = readTagFile(TaggedPath)
            assert Tags['TITLE'] == RippedTrack.Title
            assert Tags['ALBUM'] == DefaultCD.getTitle()
            assert Tags['TRACKNUMBER'] == str(RippedTrack.Number)
            assert Tags['ARTIST'] == RippedTrack.Artist
            assert Tags['PERFORMER'] == RippedTrack.Artist


def test_audiocd_dirs(
        DefaultConfig,
        DefaultCD,
):
    ExpectedDiscIDPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{utils.sanitizeFilename(DefaultCD._DiscInfo.Artists[0])}' /
        f'{utils.sanitizeFilename(DefaultCD._DiscInfo.Title)}' / 'discid.toml'
    )

    ExpectedDiscInfoPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{utils.sanitizeFilename(DefaultCD._DiscInfo.Artists[0])}' /
        f'{utils.sanitizeFilename(DefaultCD._DiscInfo.Title)}' / 'discinfo.toml'
    )

    print(f'DiscIDPath: {DefaultCD.getDiscIDPath(DefaultConfig)}')
    print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
    assert (
        str(DefaultCD.getDiscIDPath(DefaultConfig)) == str(ExpectedDiscIDPath)
    )

    print(f'DiscInfoPath: {DefaultCD.getDiscInfoPath(DefaultConfig)}')
    print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
    assert (
        str(DefaultCD.getDiscInfoPath(DefaultConfig)) ==
        str(ExpectedDiscInfoPath)
    )

def test_audiocd_multiple_media_dirs(
        DefaultConfig,
        DiscIDFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(common.MockMusicBrainz().infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')
    MBrainz = mb.MusicBrainz(DefaultConfig)
    CD = audiocd.AudioCD(DiscID, MBrainz)

    ExpectedDiscIDPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{utils.sanitizeFilename(CD._DiscInfo.Artists[0])}' /
        f'{utils.sanitizeFilename(CD._DiscInfo.Title)}' / 'Multi Disc 2' /
        'discid.toml'
    )

    ExpectedDiscInfoPath = (
        Path(DefaultConfig.getAudioArchiveDir()) /
        f'{utils.sanitizeFilename(CD._DiscInfo.Artists[0])}' /
        f'{utils.sanitizeFilename(CD._DiscInfo.Title)}' / 'Multi Disc 2' /
        'discinfo.toml'
    )

    print(f'DiscIDPath: {CD.getDiscIDPath(DefaultConfig)}')
    print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
    assert CD.getDiscIDPath(DefaultConfig) == ExpectedDiscIDPath

    print(f'DiscInfoPath: {CD.getDiscInfoPath(DefaultConfig)}')
    print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
    assert CD.getDiscInfoPath(DefaultConfig) == ExpectedDiscInfoPath


def test_audiocd_write_cue(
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


def test_get_archiver(
        fs,
        DefaultConfig,
        DefaultCD,
):
    Archiver = DefaultCD.getArchiver(DefaultConfig)
    assert Archiver


def test_get_archive_transcoder(
        fs,
        DefaultConfig,
        DefaultCD,
):
    Transcoder = DefaultCD.getArchiveTranscoder(DefaultConfig)
    assert Transcoder


def test_get_ripper(
        fs,
        DefaultConfig,
        DefaultCD,
):
    with TemporaryDirectory() as TempDir:
        Ripper = DefaultCD.getRipper(DefaultConfig, Path(TempDir))
        assert Ripper


def test_get_transcoder(
        fs,
        DefaultConfig,
        DefaultCD,
):
    Transcoder = DefaultCD.getTranscoder(DefaultConfig)
    assert Transcoder


def test_get_tagger(
        fs,
        DefaultConfig,
        DefaultCD,
):
    Tagger = DefaultCD.getTagger(DefaultConfig)
    assert Tagger
