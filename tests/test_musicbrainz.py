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
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedDefaultMusicBrainz,
        PatchedPassCommand,
):
    Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

    Expected = mb.DiscInfo(
        DefaultConfig['musicbrainz'],
        MusicBrainzMock.releaseSectors(),
        MusicBrainzMock.releaseOffsets(),
        MusicBrainzMock.releaseID(),
        MusicBrainzMock.releaseDate(),
        MusicBrainzMock.releaseArtists(),
        MusicBrainzMock.releaseTitle(),
        MusicBrainzMock.releaseTracks(),
        MusicBrainzMock.releaseBarcode(),
        None,
        None,
    )

    print(f'Info: {Info}')
    print(f'Expected: {Expected}')
    assert Info == Expected


def test_disc_info(
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedDefaultMusicBrainz,
        PatchedPassCommand,
):
    Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

    assert Info.ID == MusicBrainzMock.releaseID()
    assert Info.Title ==  MusicBrainzMock.releaseTitle()
    assert Info.Barcode ==  MusicBrainzMock.releaseBarcode()
    assert Info.Artists == MusicBrainzMock.releaseArtists()


def test_track_info(
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedDefaultMusicBrainz,
        PatchedPassCommand,
):
    Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

    assert len(Info.Tracks) == len(MusicBrainzMock.releaseTracks())

    for Track, MusicBrainzMockTrack in zip(
            Info.Tracks, MusicBrainzMock.releaseTracks()
    ):
        assert Track.Number == MusicBrainzMockTrack['number']
        assert Track.Title == MusicBrainzMockTrack['recording']['title']
        assert Track.Artist == MusicBrainzMockTrack['recording']['artist-credit-phrase']


def test_disc_info_to_dict(
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedDefaultMusicBrainz,
        PatchedPassCommand,
):
    Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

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
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedDefaultMusicBrainz,
        PatchedPassCommand,
):
    Expected = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

    InfoDict = mb.discInfoToDict(Expected)
    NewInfo = mb.getDiscInfoFromDict(DefaultConfig, InfoDict)

    print(f'NewInfo: {NewInfo}')
    print(f'Expected: {Expected}')
    assert NewInfo == Expected


def test_disc_id_to_dict(
        DefaultDiscID,
):
    Expected = {
        'id': DefaultDiscID.id,
        'freedb_id': DefaultDiscID.freedb_id,
        'submission_url': DefaultDiscID.submission_url,
        'toc_string': DefaultDiscID.toc_string,
        'first_track_num': DefaultDiscID.first_track_num,
        'last_track_num': DefaultDiscID.last_track_num,
        'sectors': DefaultDiscID.sectors,
        'mcn': DefaultDiscID.mcn,
        'tracks': [
            {
                'number': Track.number,
                'offset': Track.offset,
                'sectors': Track.sectors,
                'seconds': Track.seconds,
                'isrc': Track.isrc
            }
            for Track in DefaultDiscID.tracks
        ]
    }

    Result = mb.discIDToDict(DefaultDiscID)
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
        DefaultDiscID,
):
    Dict = mb.discIDToDict(DefaultDiscID)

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
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        InputSequenceFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.multiinfo)

    Input = InputSequenceFactory([
        '1', # Select release
        'y', # Confirm release
        'n', # Do not submit
    ])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            DefaultDiscID.sectors,
            DefaultDiscID.offsets,
            MusicBrainzMock.releaseID2(),
            MusicBrainzMock.releaseDate(),
            MusicBrainzMock.releaseArtists(),
            MusicBrainzMock.releaseTitle2(),
            MusicBrainzMock.releaseTracks2(),
            MusicBrainzMock.releaseBarcode2(),
            None,
            None,
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_releases_retry(
        monkeypatch,
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        InputSequenceFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.multiinfo)

    Input = InputSequenceFactory([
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
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            DefaultDiscID.sectors,
            DefaultDiscID.offsets,
            MusicBrainzMock.releaseID2(),
            MusicBrainzMock.releaseDate(),
            MusicBrainzMock.releaseArtists(),
            MusicBrainzMock.releaseTitle2(),
            MusicBrainzMock.releaseTracks2(),
            MusicBrainzMock.releaseBarcode2(),
            None,
            None,
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media(
        monkeypatch,
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        InputSequenceFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.multimedia)

    Input = InputSequenceFactory([
        '1', # Select medium
        'y', # Confirm medium
        'n', # Do not submit
    ])

    def genInput(Prompt: str):
        print(Prompt)
        return Input.generateInput()

    with monkeypatch.context() as M:
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            DefaultDiscID.sectors,
            DefaultDiscID.offsets,
            MusicBrainzMock.releaseID(),
            MusicBrainzMock.releaseDate(),
            MusicBrainzMock.releaseArtists(),
            MusicBrainzMock.releaseTitle(),
            MusicBrainzMock.releaseTracks2(),
            MusicBrainzMock.releaseBarcode(),
            MusicBrainzMock.releaseDiscNum2(),
            MusicBrainzMock.releaseDiscNumTitle2(),
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media_retry(
        monkeypatch,
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        InputSequenceFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.multimedia)

    Input = InputSequenceFactory([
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
        M.setattr('builtins.input', genInput)

        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            DefaultDiscID.sectors,
            DefaultDiscID.offsets,
            MusicBrainzMock.releaseID(),
            MusicBrainzMock.releaseDate(),
            MusicBrainzMock.releaseArtists(),
            MusicBrainzMock.releaseTitle(),
            MusicBrainzMock.releaseTracks2(),
            MusicBrainzMock.releaseBarcode(),
            MusicBrainzMock.releaseDiscNum2(),
            MusicBrainzMock.releaseDiscNumTitle2(),
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_lookup_missing_data(
        monkeypatch,
        MusicBrainzMock,
        DefaultDiscID,
        DefaultConfig,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.infoMissingData)

    with monkeypatch.context() as M:
        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DefaultDiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            MusicBrainzMock.releaseSectors(),
            MusicBrainzMock.releaseOffsets(),
            MusicBrainzMock.releaseID(),
            None,
            MusicBrainzMock.releaseArtists(),
            MusicBrainzMock.releaseTitle(),
            MusicBrainzMock.releaseTracks(),
            None,
            None,
            None,
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected


def test_multiple_media_match(
        MusicBrainzMock,
        DiscIDFactory,
        DefaultConfig,
        PatchedMusicBrainzFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.infoMultiDisc)

    DiscID = DiscIDFactory(ID='disc2')

    print(f'DiscID: {DiscID.id}')
    Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DiscID)

    Expected = mb.DiscInfo(
        DefaultConfig['musicbrainz'],
        MusicBrainzMock.releaseSectors(),
        MusicBrainzMock.releaseOffsets(),
        MusicBrainzMock.releaseID(),
        MusicBrainzMock.releaseDate(),
        MusicBrainzMock.releaseArtists(),
        MusicBrainzMock.releaseTitle(),
        MusicBrainzMock.releaseTracks2(),
        MusicBrainzMock.releaseBarcode(),
        MusicBrainzMock.releaseDiscNum2(),
        MusicBrainzMock.releaseDiscNumTitle2(),
    )

    print(f'Info: {Info}')
    print(f'Expected: {Expected}')
    assert Info == Expected


def test_submit_cdstub(
        monkeypatch,
        MusicBrainzMock,
        DiscIDFactory,
        DefaultConfig,
        SplinterBrowserFactory,
        InputSequenceFactory,
        PatchedMusicBrainzFactory: Callable,
        PatchedSplinterBrowserFactory: Callable,
        PatchedPassCommand,
):
    PatchedMusicBrainzFactory(MusicBrainzMock.infoCDStub)

    Log = []
    PatchedSplinterBrowserFactory(Log)

    with monkeypatch.context() as M:
        Input = InputSequenceFactory([
            'y', # Submit test data
            'y', # Confirm subit
            'n', # Don't submit expected data
        ])

        def genInput(Prompt: str):
            print(Prompt)
            return Input.generateInput()

        M.setattr('builtins.input', genInput)

        DiscID = DiscIDFactory(ID='cdstub')
        print(f'DiscID: {DiscID.id}')

        Info = mb.MusicBrainz(DefaultConfig).getDiscInfo(DiscID)

        Expected = mb.DiscInfo(
            DefaultConfig['musicbrainz'],
            DiscID.sectors,
            DiscID.offsets,
            MusicBrainzMock.infoCDStub['cdstub']['id'],
            None,
            [MusicBrainzMock.infoCDStub['cdstub']['artist']],
            MusicBrainzMock.infoCDStub['cdstub']['title'],
            MusicBrainzMock.infoCDStub['cdstub']['track-list'],
            None,
            None,
            None,
        )

        print(f'Info: {Info}')
        print(f'Expected: {Expected}')
        assert Info == Expected

        ExpectedLog = mb.MusicBrainz.loginCommands(DefaultConfig['musicbrainz'])
        ExpectedLog += mb.MusicBrainz.CDStubCommands(
            Info.Title, Info.Artists[0], Info.Tracks
        )
        ExpectedLog += mb.MusicBrainz.CDStubReleaseCommands()

        print(f'Log: {Log}')
        print(f'ExpectedLog: {ExpectedLog}')
        assert(Log == ExpectedLog)
