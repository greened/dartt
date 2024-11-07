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
from dartt.ripper import CDParanoiaRipper

def test_collection(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
):
    Config = configFactory()
    DiscID = DiscIDFactory()
    DiscIDDict = mb.discIDToDict(DiscID)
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

        # Convert mock DiscID to real DiscID.
        ExpectedDiscIDs = [mb.getDiscIDFromDict(DiscIDDict)]
        ExpectedDiscInfos = [CD.getDiscInfo()]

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

                IDPath = AudioCD.getDiscIDPath(Config)
                InfoPath = AudioCD.getDiscInfoPath(Config)

                assert IDPath.exists()
                assert InfoPath.exists()

                with open(IDPath, 'rb') as DiscIDFile:
                    DiscIDMap = tomllib.load(DiscIDFile)
                with open(InfoPath, 'rb') as DiscInfoFile:
                    DiscInfoMap = tomllib.load(DiscInfoFile)

                print(f'DiscIDMap: {DiscIDMap}')
                print(f'DiscInfoMap: {DiscInfoMap}')

                DiscID = mb.getDiscIDFromDict(DiscIDMap) if DiscIDMap else None
                DiscInfo = mb.getDiscInfoFromDict(Config, DiscInfoMap) if DiscInfoMap else None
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

        Coll = Collection(Config, MBrainz)
        Coll.addDisc(CD)
        checkCollection(Coll, ExpectedDiscIDs, ExpectedDiscInfos)

        # See if we read the cache properly.
        Coll2 = Collection(Config, MBrainz)
        checkCollection(Coll2, ExpectedDiscIDs, ExpectedDiscInfos)

        for DiscIDMap, DiscIDPath, DiscInfoMap, DiscInfoPath in Coll2._getAudioDiscCacheMaps():
            for TrackMap in DiscInfoMap['tracks']:
                print(f'Updating track: {TrackMap}')
                del TrackMap['recording']['id']
            Coll2._writeCacheMap(DiscInfoMap, DiscInfoPath)

        QueriedMusicBrainz = [False]
        def mbGetRelease(*args, **kwargs):
            print('mbGetRelease')
            QueriedMusicBrainz[0] = True
            return MB.info

        M.setattr('musicbrainzngs.get_releases_by_discid', mbGetRelease)

        # See if we update missing cache entries properly.
        Coll3 = Collection(Config, MBrainz)
        assert QueriedMusicBrainz[0]
        checkCollection(Coll3, ExpectedDiscIDs, ExpectedDiscInfos)
