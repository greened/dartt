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
import sh
import tomllib
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
from dartt.collection import Collection
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical

from . import common


def test_audio_collection(
        monkeypatch,
        DefaultConfig,
        DefaultDiscID,
        DefaultCD,
        MusicBrainzMock,
        DefaultMusicBrainz,
        PatchedDefaultDiscID,
        PatchedDefaultArchiveSubprocess,
):
    DiscIDDict = mb.discIDToDict(DefaultDiscID)

    CDTracks =  DefaultCD.getTrackInfo()

    # Convert mock DiscID to real DiscID.
    ExpectedDiscIDs = [mb.getDiscIDFromDict(DiscIDDict)]
    ExpectedDiscInfos = [DefaultCD.getDiscInfo()]

    def checkCollection(Coll, ExpectedDiscIDs, ExpectedDiscInfos):
        for AudioCD, ExpectedID, ExpectedInfo in zip(
                Coll.getAudioDiscs(), ExpectedDiscIDs, ExpectedDiscInfos
        ):
            # Convert to a "real" discID with hash of tracks, etc.
            AudioCDDiscIDDict = mb.discIDToDict(AudioCD.getDiscID())
            AudioCDDiscID = mb.getDiscIDFromDict(AudioCDDiscIDDict)

            assert (
                mb.discIDToDict(AudioCDDiscID) ==
                mb.discIDToDict(ExpectedID)
            )
            assert AudioCD.getDiscInfo() == ExpectedInfo

            IDPath = AudioCD.getDiscIDPath(DefaultConfig)
            InfoPath = AudioCD.getDiscInfoPath(DefaultConfig)

            assert IDPath.exists()
            assert InfoPath.exists()

            with open(IDPath, 'rb') as DiscIDFile:
                DiscIDMap = tomllib.load(DiscIDFile)
            with open(InfoPath, 'rb') as DiscInfoFile:
                DiscInfoMap = tomllib.load(DiscInfoFile)

            print(f'DiscIDMap: {DiscIDMap}')
            print(f'DiscInfoMap: {DiscInfoMap}')

            DiscID = mb.getDiscIDFromDict(DiscIDMap) if DiscIDMap else None
            DiscInfo = (
                mb.getDiscInfoFromDict(DefaultConfig, DiscInfoMap)
                if DiscInfoMap else None
            )
            assert DiscID
            assert DiscInfo
            print(f'DiscID: {DiscID}')
            print(f'ExpectedID: {ExpectedID}')
            assert (
                mb.discIDToDict(DiscID) ==
                mb.discIDToDict(ExpectedID)
            )
            print(f'DiscInfo: {DiscInfo}')
            print(f'ExpectedInfo: {ExpectedInfo}')
            print(f'Equal: {DiscInfo == ExpectedInfo}')
            assert DiscInfo == ExpectedInfo

    Coll = Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(DefaultCD)
    checkCollection(Coll, ExpectedDiscIDs, ExpectedDiscInfos)

    # See if we read the cache properly.
    Coll2 = Collection(DefaultConfig, DefaultMusicBrainz)
    checkCollection(Coll2, ExpectedDiscIDs, ExpectedDiscInfos)

    for DiscIDMap, DiscIDPath, DiscInfoMap, DiscInfoPath in Coll2._getAudioDiscCacheMaps():
        for TrackMap in DiscInfoMap['tracks']:
            print(f'Updating track: {TrackMap}')
            del TrackMap['recording']['id']
        Coll2._writeAudioCacheMap(DiscInfoMap, DiscInfoPath)

    QueriedMusicBrainz = [False]
    def mbGetRelease(*args, **kwargs):
        print('mbGetRelease')
        QueriedMusicBrainz[0] = True
        return MusicBrainzMock.info

    with monkeypatch.context() as M:
        M.setattr('musicbrainzngs.get_releases_by_discid', mbGetRelease)

        # See if we update missing cache entries properly.
        Coll3 = Collection(DefaultConfig, DefaultMusicBrainz)
        assert QueriedMusicBrainz[0]
        checkCollection(Coll3, ExpectedDiscIDs, ExpectedDiscInfos)


def test_video_collection(
        monkeypatch,
        DefaultConfig,
        TVBD,
        MovieBD,
        DefaultMusicBrainz,
        PatchedDefaultArchiveSubprocess,
):
    ExpectedDiscInfos = [
        common.getExpectedBDCollectionInfoDict(TVBD),
        common.getExpectedBDCollectionInfoDict(MovieBD),
    ]

    def checkCollection(Coll, ExpectedDiscInfos):
        for VideoDisc, ExpectedDiscInfo in zip(
                Coll.getVideoDiscs(), ExpectedDiscInfos
        ):
            InfoPath = VideoDisc.getDiscInfoPath(DefaultConfig)

            assert InfoPath.exists()

            with open(InfoPath, 'rb') as DiscInfoFile:
                DiscInfoMap = tomllib.load(DiscInfoFile)

            print(f'DiscInfoMap: {DiscInfoMap}')

            assert DiscInfoMap == ExpectedDiscInfo

    Coll = Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(TVBD)
    Coll.addDisc(MovieBD)
    checkCollection(Coll, ExpectedDiscInfos)

    # See if we read the cache properly.
    Coll2 = Collection(DefaultConfig, DefaultMusicBrainz)
    checkCollection(Coll2, ExpectedDiscInfos)

    for DiscInfoMap, DiscInfoPath in Coll2._getVideoDiscCacheMaps():
        print(f'Updating info: {DiscInfoMap}')
        DiscInfoMap['name'] += ' Updated'
        Coll2._writeVideoCacheMap(DiscInfoMap, DiscInfoPath)

    for Info in ExpectedDiscInfos:
        Info['name'] += ' Updated'

    Coll3 = Collection(DefaultConfig, DefaultMusicBrainz)
    checkCollection(Coll3, ExpectedDiscInfos)


def test_video_collection_with_tracks(
        monkeypatch,
        DefaultConfig,
        TVBDWithTracks,
        MovieBDWithTracks,
        DefaultMusicBrainz,
        PatchedDefaultArchiveSubprocess,
):
    ExpectedDiscInfos = [
        common.getExpectedBDCollectionInfoDict(TVBDWithTracks),
        common.getExpectedBDCollectionInfoDict(MovieBDWithTracks),
    ]

    def checkCollection(Coll, ExpectedDiscInfos):
        for VideoDisc, ExpectedDiscInfo in zip(
                Coll.getVideoDiscs(), ExpectedDiscInfos
        ):
            InfoPath = VideoDisc.getDiscInfoPath(DefaultConfig)

            assert InfoPath.exists()

            with open(InfoPath, 'rb') as DiscInfoFile:
                DiscInfoMap = tomllib.load(DiscInfoFile)

            print(f'DiscInfoMap: {DiscInfoMap}')

            assert DiscInfoMap == ExpectedDiscInfo

    Coll = Collection(DefaultConfig, DefaultMusicBrainz)
    Coll.addDisc(TVBDWithTracks)
    Coll.addDisc(MovieBDWithTracks)
    checkCollection(Coll, ExpectedDiscInfos)

    # See if we read the cache properly.
    Coll2 = Collection(DefaultConfig, DefaultMusicBrainz)
    checkCollection(Coll2, ExpectedDiscInfos)

    for DiscInfoMap, DiscInfoPath in Coll2._getVideoDiscCacheMaps():
        print(f'Updating info: {DiscInfoMap}')
        DiscInfoMap['name'] += ' Updated'
        Coll2._writeVideoCacheMap(DiscInfoMap, DiscInfoPath)

    for Info in ExpectedDiscInfos:
        Info['name'] += ' Updated'

    Coll3 = Collection(DefaultConfig, DefaultMusicBrainz)
    checkCollection(Coll3, ExpectedDiscInfos)
