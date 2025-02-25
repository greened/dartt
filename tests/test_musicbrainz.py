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
            Config['musicbrainz'],
            MB.releaseSectors(),
            MB.releaseOffsets(),
            MB.releaseID(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle(),
            MB.releaseTracks(),
            MB.releaseBarcode(),
            None,
            None,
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
            'discnumtitle': 'None',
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
    NewInfo = mb.getDiscInfoFromDict(Config, InfoDict)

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

    Input = inputSequenceFactory([
        '1', # Select release
        'y', # Confirm release
        'n', # Do not submit
    ])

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
            Config['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MB.releaseID2(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle2(),
            MB.releaseTracks2(),
            MB.releaseBarcode2(),
            None,
            None,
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

    Input = inputSequenceFactory([
        '0', # Select release
        'n', # Wrong release
        '1', # Select release
        'y', # Confirm release
        'n', # Do not submit
    ])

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
            Config['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MB.releaseID2(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle2(),
            MB.releaseTracks2(),
            MB.releaseBarcode2(),
            None,
            None,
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

    Input = inputSequenceFactory([
        '1', # Select medium
        'y', # Confirm medium
        'n', # Do not submit
    ])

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
            Config['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MB.releaseID(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle(),
            MB.releaseTracks2(),
            MB.releaseBarcode(),
            MB.releaseDiscNum2(),
            MB.releaseDiscNumTitle2(),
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

    Input = inputSequenceFactory([
        '0', # Select medium
        'n', # Wrong medium
        '1', # Select medium
        'y', # Confirm medium
        'n', # Do not submit
    ])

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
            Config['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MB.releaseID(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle(),
            MB.releaseTracks2(),
            MB.releaseBarcode(),
            MB.releaseDiscNum2(),
            MB.releaseDiscNumTitle2(),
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
            Config['musicbrainz'],
            MB.releaseSectors(),
            MB.releaseOffsets(),
            MB.releaseID(),
            None,
            MB.releaseArtists(),
            MB.releaseTitle(),
            MB.releaseTracks(),
            None,
            None,
            None,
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
            Config['musicbrainz'],
            MB.releaseSectors(),
            MB.releaseOffsets(),
            MB.releaseID(),
            MB.releaseDate(),
            MB.releaseArtists(),
            MB.releaseTitle(),
            MB.releaseTracks2(),
            MB.releaseBarcode(),
            MB.releaseDiscNum2(),
            MB.releaseDiscNumTitle2(),
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_submit_cdstub(
        monkeypatch,
        MBFactory,
        DiscIDFactory,
        configFactory,
        SplinterBrowserFactory,
        inputSequenceFactory,
):
    MB = MBFactory()
    DiscID = DiscIDFactory(ID='cdstub')
    Config = configFactory()

    with monkeypatch.context() as M:
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.infoCDStub
        )
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        Log = []

        M.setattr(
            'splinter.Browser',
            lambda driver_name:
            SplinterBrowserFactory(
                driver_name,
            ).addLog(Log)
        )

        Input = inputSequenceFactory([
            'y', # Submit test data
            'y', # Confirm subit
            'n', # Don't submit expected data
        ])

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        print(f'DiscID: {DiscID.id}')
        Info = mb.MusicBrainz(Config).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            Config['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MB.infoCDStub['cdstub']['id'],
            None,
            [MB.infoCDStub['cdstub']['artist']],
            MB.infoCDStub['cdstub']['title'],
            MB.infoCDStub['cdstub']['track-list'],
            None,
            None,
            None,
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected

        ExpectedLog = mb.MusicBrainz.loginCommands(Config['musicbrainz'])
        ExpectedLog += mb.MusicBrainz.CDStubCommands(
            Info.Title, Info.Artists[0], Info.Tracks
        )
        ExpectedLog += mb.MusicBrainz.CDStubReleaseCommands()

        print(f'Log: {Log}')
        print(f'ExpectedLog: {ExpectedLog}')
        assert(Log == ExpectedLog)
