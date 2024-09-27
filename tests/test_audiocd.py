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
        assert CD.getArtists() == [ MB.releaseArtistName(), 'Her Band' ]
        for Track, MBTrack in zip(CD.getTrackInfo(), MB.releaseTracks()):
            assert Track.Number == MBTrack['number']
            assert Track.Title == MBTrack['title']
            assert Track.Artist == MBTrack['artist']

def test_disc_id_to_dict(
    DiscIDFactory: Callable,
):
    DiscID = DiscIDFactory()

    Expected = {
        'id': DiscID.id,
        'freedb_id': DiscID.freedb_id,
        'submission_url': DiscID.submission_url,
        'toc_string': DiscID.toc_string,
        'first_track_num': DiscID.first_track_num,
        'last_track_num': DiscID.last_track_num,
        'sectors': DiscID.sectors,
        'mcn': DiscID.mcn,
        'tracks': [
            {
                'number': Track.number,
                'offset': Track.offset,
                'sectors': Track.sectors,
                'seconds': Track.seconds,
                'isrc': Track.isrc
            }
            for Track in DiscID.tracks
        ]
    }

    Result = audiocd.discIDToDict(DiscID)
    assert Result == Expected


def test_disc_id_to_dict_no_mcn_no_isrc(
    DiscIDFactory: Callable,
):
    DiscID = DiscIDFactory(IncludeOptional=False)

    Expected = {
        'id': DiscID.id,
        'freedb_id': DiscID.freedb_id,
        'submission_url': DiscID.submission_url,
        'toc_string': DiscID.toc_string,
        'first_track_num': DiscID.first_track_num,
        'last_track_num': DiscID.last_track_num,
        'sectors': DiscID.sectors,
        'mcn': '',
        'tracks': [
            {
                'number': Track.number,
                'offset': Track.offset,
                'sectors': Track.sectors,
                'seconds': Track.seconds,
                'isrc': ''
            }
            for Track in DiscID.tracks
        ]
    }

    Result = audiocd.discIDToDict(DiscID)
    assert Result == Expected


def test_get_disc_id_from_dict(
    DiscIDFactory: Callable,
):
    DiscID = DiscIDFactory()

    Dict = audiocd.discIDToDict(DiscID)

    Expected = discid.put(
        Dict['first_track_num'],
        Dict['last_track_num'],
        Dict['sectors'],
        [Track['offset'] for Track in Dict['tracks']]
    )

    NewDiscID = audiocd.getDiscIDFromDict(Dict)
    assert audiocd.isDiscIDEqual(NewDiscID, Expected)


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
    DiscIDDict = audiocd.discIDToDict(DiscID)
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

        # Convert mock DiscID to real DiscID.
        ExpectedDiscID = audiocd.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = CD.getDiscIDPath(Config)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = audiocd.getDiscIDFromDict(ReadDiscIDDict)
        assert audiocd.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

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
    DiscIDDict = audiocd.discIDToDict(DiscID)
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
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac'
                          else commandFactory(Name, 'password')))

        RippedTracks = CD.rip(Config)

        assert len(RippedTracks) == len(CDTracks)

        # Convert mock DiscID to real DiscID.
        ExpectedDiscID = audiocd.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = CD.getDiscIDPath(Config)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = audiocd.getDiscIDFromDict(ReadDiscIDDict)
        assert audiocd.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

        for RippedTrack, CDTrack in zip(RippedTracks, CDTracks):
            ExpectedPath = Ripper.getArchivedPath(RippedTrack)
            assert ExpectedPath.exists()
            assert RippedTrack.Number == CDTrack.Number
            assert RippedTrack.Title ==  CDTrack.Title
            assert RippedTrack.Artist == CDTrack.Artist
