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
import pytest
from typing import Callable, Dict, Iterable, Sequence

import dartt.musicbrainz as mb

def test_lookup(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID(),
                'sectors': MB.releaseSectors(),
                'offsets': MB.releaseOffsets(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle(),
                'barcode': MB.releaseBarcode(),
                'tracks': MB.releaseTracks(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected

def test_disc_info(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        assert Info.ID == MB.releaseID()
        assert Info.Title ==  MB.releaseTitle()
        assert Info.Barcode ==  MB.releaseBarcode()
        assert Info.Artists == MB.releaseArtists()

def test_track_info(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        assert len(Info.Tracks) == len(MB.releaseTracks())

        for Track, MBTrack in zip(Info.Tracks, MB.releaseTracks()):
            assert Track.Number == MBTrack['number']
            assert Track.Title == MBTrack['recording']['title']
            assert Track.Artist == MBTrack['recording']['artist-credit-phrase']


def test_disc_info_to_dict(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = {
            'id': Info.ID,
            'title': Info.Title,
            'barcode': Info.Barcode,
            'artists': Info.Artists,
            'date': Info.Date,
            'sectors': Info.Sectors,
            'offsets': Info.Offsets,
            'discnum': 'None',
            'tracks': [
                {
                    'number': Track.Number,
                    'length': Track.Length,
                    'recording': {
                        'id': Track.ID,
                        'title': Track.Title,
                        'artist-credit-phrase': Track.Artist,
                        'length': Track.Length,
                    },
                } for Track in Info.Tracks
            ],
        }

    Result = mb.discInfoToDict(Info)
    assert Result == Expected


def test_get_disc_info_from_dict(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Expected = mb.MusicBrainz(Config).getDiscInfo(DiscID)

    InfoDict = mb.discInfoToDict(Expected)
    NewInfo = mb.getDiscInfoFromDict(InfoDict)

    print(f'NewInfo: {NewInfo}')
    print(f'Expected: {Expected}')
    assert NewInfo == Expected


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

    Result = mb.discIDToDict(DiscID)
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

    Result = mb.discIDToDict(DiscID)
    assert Result == Expected


def test_get_disc_id_from_dict(
    DiscIDFactory: Callable,
):
    DiscID = DiscIDFactory()

    Dict = mb.discIDToDict(DiscID)

    Expected = discid.put(
        Dict['first_track_num'],
        Dict['last_track_num'],
        Dict['sectors'],
        [Track['offset'] for Track in Dict['tracks']]
    )

    NewDiscID = mb.getDiscIDFromDict(Dict)
    assert mb.isDiscIDEqual(NewDiscID, Expected)


def test_multiple_releases(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
        inputSequenceFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    Input = inputSequenceFactory(['1', 'y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.multiinfo
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID2(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle2(),
                'barcode': MB.releaseBarcode2(),
                'tracks': MB.releaseTracks2(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_releases_retry(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
        inputSequenceFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    Input = inputSequenceFactory(['0', 'n', '1', 'y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.multiinfo
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID2(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle2(),
                'barcode': MB.releaseBarcode2(),
                'tracks': MB.releaseTracks2(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
        inputSequenceFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    Input = inputSequenceFactory(['1', 'y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.multimedia
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle(),
                'barcode': MB.releaseBarcode(),
                'discnum': 2,
                'tracks': MB.releaseTracks2(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media_retry(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
        inputSequenceFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    Input = inputSequenceFactory(['0', 'n', '1', 'y'])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.multimedia
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle(),
                'barcode': MB.releaseBarcode(),
                'discnum': 2,
                'tracks': MB.releaseTracks2(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_lookup_missing_data(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory()
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.infoMissingData)
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID(),
                'sectors': MB.releaseSectors(),
                'offsets': MB.releaseOffsets(),
                'date': 'None',
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle(),
                'barcode': 'None',
                'tracks': MB.releaseTracks(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media_match(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory(ID='disc2')
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.infoMultiDisc
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        print(f'DiscID: {DiscID.id}')
        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            {
                'id': MB.releaseID(),
                'sectors': MB.releaseSectors(),
                'offsets': MB.releaseOffsets(),
                'date': MB.releaseDate(),
                'artists': MB.releaseArtists(),
                'title': MB.releaseTitle(),
                'barcode': MB.releaseBarcode(),
                'discnum': 2,
                'tracks': MB.releaseTracks2(),
            },
            DiscID
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected
