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
from importlib.metadata import version
from pathlib import Path
import tomllib
from typing import Callable

import dartt.audiocd  as audiocd
import dartt.config as config
import dartt.musicbrainz as mb
import dartt.optical as optical
from dartt.ripper import CDParanoiaRipper
import dartt.transcoder as transcoder

def test_audiocd(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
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

        assert CD.getTitle() == MB.releaseTitle()
        assert CD.getArtists() == MB.releaseArtists()
        for Track, MBTrack in zip(CD.getTrackInfo(), MB.releaseTracks()):
            assert Track.Number == MBTrack['number']
            assert Track.Title == MBTrack['recording']['title']
            assert Track.Artist == MBTrack['recording']['artist-credit-phrase']


def test_audiocd_rip(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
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
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()

        Ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())
        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          commandFactory(Name, 'password')))

        RippedTracks = CD.rip(Config)

        assert len(RippedTracks) == len(CDTracks)

        for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = Ripper.getArchivedPath(RippedTrack)
            assert ExpectedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist


def test_audiocd_transcode(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()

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
        CDTracks =  CD.getTrackInfo()

        Ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())
        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac'
                          else commandFactory(Name, 'password')))

        RippedTracks = CD.rip(Config)
        assert len(RippedTracks) == len(CDTracks)

        TranscodedTracks = CD.transcode(Config)
        assert len(TranscodedTracks) == len(CDTracks)

        Transcoder = transcoder.FlacTranscoder(Config)

        for TranscodedTrack, CDTrack in zip(TranscodedTracks, CDTracks):
            ArchivedPath, TranscodedPath, AudioTrack = TranscodedTrack
            ExpectedPath = Transcoder.getTranscodedPath(AudioTrack)
            assert ExpectedPath.exists()


def test_audiocd_tag(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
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
        CDTracks =  CD.getTrackInfo()

        Ripper = CDParanoiaRipper(Config)

        RipPath = Path(Config.getAudioArchiveDir())

        Tags = dict()

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac' else
                          MetaFlacCommand.run(Args, Tags)
                          if Args[0] == '/usr/bin/metaflac' else
                          commandFactory(Name, 'password')))

        RippedTracks = CD.rip(Config)
        assert len(RippedTracks) == len(CDTracks)

        TranscodedTracks = CD.transcode(Config)
        assert len(TranscodedTracks) == len(CDTracks)

        TaggedTracks = CD.tag(Config)
        assert len(TaggedTracks) == len(CDTracks)

        import dartt.tagger as tagger

        for TaggedTrack, CDTrack in zip(TaggedTracks, CDTracks):
            TaggedPath, AudioTrack = TaggedTrack
            assert TaggedPath.exists()
            Tags = tagger.readTagFile(TaggedPath)
            print(f'From {TaggedPath} Got tags: {Tags}')
            assert Tags['TITLE'] == CDTrack.Title
            assert Tags['ALBUM'] == CD.getTitle()
            assert Tags['TRACKNUMBER'] == str(CDTrack.Number)
            assert Tags['ARTIST'] == CDTrack.Artist
            assert Tags['PERFORMER'] == CDTrack.Artist


def test_audiocd_dirs(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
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
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        ExpectedDiscIDPath = (
            Path(Config.getAudioArchiveDir()) /
            f'{CD._DiscInfo.Artists[0]}' /
            f'{CD._DiscInfo.Title}' / 'discid.toml'
        )

        ExpectedDiscInfoPath = (
            Path(Config.getAudioArchiveDir()) /
            f'{CD._DiscInfo.Artists[0]}' /
            f'{CD._DiscInfo.Title}' / 'discinfo.toml'
        )

        print(f'DiscIDPath: {CD.getDiscIDPath(Config)}')
        print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
        assert CD.getDiscIDPath(Config) == ExpectedDiscIDPath

        print(f'DiscInfoPath: {CD.getDiscInfoPath(Config)}')
        print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
        assert CD.getDiscInfoPath(Config) == ExpectedDiscInfoPath


def test_audiocd_multiple_media_dirs(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory(ID='disc2')
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.infoMultiDisc
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('sh.Command', lambda Name: commandFactory(Name, 'password'))

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)

        ExpectedDiscIDPath = (
            Path(Config.getAudioArchiveDir()) /
            f'{CD._DiscInfo.Artists[0]}' /
            f'{CD._DiscInfo.Title}' / 'Multi Disc 2' / 'discid.toml'
        )

        ExpectedDiscInfoPath = (
            Path(Config.getAudioArchiveDir()) /
            f'{CD._DiscInfo.Artists[0]}' /
            f'{CD._DiscInfo.Title}' / 'Multi Disc 2' / 'discinfo.toml'
        )

        print(f'DiscIDPath: {CD.getDiscIDPath(Config)}')
        print(f'ExpectedDiscIDPath: {ExpectedDiscIDPath}')
        assert CD.getDiscIDPath(Config) == ExpectedDiscIDPath

        print(f'DiscInfoPath: {CD.getDiscInfoPath(Config)}')
        print(f'ExpectedDiscInfoPath: {ExpectedDiscInfoPath}')
        assert CD.getDiscInfoPath(Config) == ExpectedDiscInfoPath


def test_audiocd_write_cue(
    tmp_path,
    monkeypatch,
    configFactory: Callable,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    MB = MBFactory()
    CDParanoiaCommand = CDParanoiaCommandFactory()
    FlacCommand = FlacCommandFactory()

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
        CDTracks =  CD.getTrackInfo()

        ArchivePath = Path(Config.getAudioArchiveDir())
        AudioPath = ArchivePath / 'test.flac'
        CuePath = ArchivePath / 'test.cue'

        DiscPerformer = ' '.join(CD.getDiscInfo().Artists)
        DiscTitle = CD.getTitle()
        if CD.hasNum():
            DiscTitle += f'Disc {CD.DiscNum} - {CD.getNumTitle()}'

        ExpectedCue = f"""REM DISCID {CD.getDiscID().id}
REM COMMENT "dartt {version("dartt")}"
CATALOG {CD.getDiscID().mcn}
PERFORMER "{DiscPerformer}"
TITLE "{DiscTitle}"
FILE "{AudioPath}" WAVE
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

        CD.writeCue(CuePath, AudioPath)

        assert CuePath.exists()

        with open(CuePath, 'r') as CueFile:
            CueText = CueFile.read()

            assert CueText == ExpectedCue
