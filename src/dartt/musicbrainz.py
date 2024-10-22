# FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>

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
import logging
import musicbrainzngs as mb
import sh
import time
from typing import List

import dartt.config as config
import dartt.utils as utils

class TrackInfo:
    def __init__(
            self,
            Disc,
            Info: dict
    ):
        self._Number = Info['number']
        self._Length = Info.get('length', None)
        Recording = Info['recording']
        self._ID = Recording['id']
        if not self._Length:
            self._Length = Recording.get('length', None)
        self._Title = Recording['title']
        self._Artist = Recording['artist-credit-phrase']
        self._Disc = Disc

    @property
    def Disc(self):
        return self._Disc

    @property
    def ID(self):
        return self._ID

    @property
    def Number(self):
        return self._Number

    @property
    def Title(self):
        return self._Title

    @property
    def Artist(self):
        return self._Artist

    @property
    def Length(self):
        return self._Length

    def __repr__(self):
        return (
            f'ID {self.ID} Track {self.Number}: {self.Title} - {self.Artist} '
            f'Length: {self.Length}'
        )

    def __eq__(self, Other):
        return (
            self.ID ==  Other.ID and
            self.Number ==  Other.Number and
            self.Title ==  Other.Title and
            self.Artist ==  Other.Artist and
            self.Length ==  Other.Length
        )

class DiscInfo:
    def __init__(
            self,
            Info: dict,
            DiscIDDisc: discid.Disc = None,
    ):
        self._Sectors = None
        self._Offsets = None
        self._ID = None
        self._Date = None
        self._Artists = []
        self._Title = None
        self._Tracks = []
        self._Barcode = None
        self._DiscNum = None

        logging.debug(f'MB info: {Info}')

        def printArtist(Artist: List, Indent: str = ''):
            print(Indent, end='')
            for Credit in Artist:
                if isinstance(Credit, str):
                    print(f' {Credit} ', end='')
                    continue
                print(f'{Credit["artist"]["name"]}', end='')
            print('')


        def printMedium(Medium: dict, Indent: str = ''):
            print(f'{Indent}  Medium {Medium["format"]}')
            for Track in Medium['track-list']:
                print(
                    f'{Indent}    {Track["number"]:>02} '
                    f'{Track["recording"]["title"]}'
                )

        def printRelease(Release: dict, Indent: str = ''):
            print(f'{Indent}{Release["title"]}')
            printArtist(Release['artist-credit'], Indent=f'{Indent}  ')
            for Medium in Release['medium-list']:
                printMedium(Medium, Indent=f'{Indent}  ')

        def queryRelease(Releases: List):
            while True:
                ReleaseTitles = [Release['title'] for Release in Releases]
                Choice, Result = utils.menu(
                    f'DiscID {DiscIDDisc.id} releases, select one',
                    ReleaseTitles
                )
                Release = Releases[Choice]
                print('Chosen release:')
                printRelease(Release, Indent='  ')
                if utils.yesno('Process this release'):
                    return Release

        def findMedium(Media: List, Release: dict, Disc: discid.Disc):
            for Count, Medium in enumerate(Media):
                print(f'{Medium["disc-list"]}')
                assert len(Medium['disc-list']) == 1, 'unexpected multiple discs in medium'

                MediumDisc = Medium['disc-list'][0]
                if MediumDisc['id'] == Disc.id:
                    print(f'Found disc {Count+1} for {Release["title"]}')
                    self._DiscNum = Count+1
                    return Medium

        def queryMedium(Media: List, Release: dict):
            while True:
                MediumInfo = [
                    f'{Medium["format"]} {len(Medium["track-list"])} tracks'
                    for Medium in Media
                ]
                Choice, Result = utils.menu(
                    f'Release media for {Release["title"]}, select one',
                    MediumInfo
                )
                Medium = Media[Choice]
                print('Chosen medium:')
                printMedium(Medium, Indent='  ')
                if utils.yesno('Process this medium'):
                    self._DiscNum = Choice+1
                    return Medium

        def processReleases(Releases: dict, Info: dict, Disc: discid.Disc):
            Release = Releases[0]

            if len(Releases) != 1:
                Release = queryRelease(Releases)

            self._ID = Release['id']
            self._Title = Release['title']
            self._Date = Release.get('date', None)
            ArtistCredits = Release['artist-credit']
            for Artist in ArtistCredits:
                if isinstance(Artist, str):
                    continue
                self._Artists.append(Artist['artist']['name'])

            self._Barcode = Release.get('barcode', None)
            if self._Barcode == 'None':
                self._Barcode = None

            Media = Release['medium-list']
            Medium = Media[0]
            if len(Media) != 1:
                Medium = None

                # See if there's a match to the DiscID
                ReleaseDisc = Info.get('disc', None)
                if ReleaseDisc:
                    Medium = findMedium(Media, Release, Disc)

                if not Medium:
                    Medium = queryMedium(Media, Release)

            TrackList = []
            for Track in Medium['track-list']:
                TrackList.append(TrackInfo(self, Track))

            if TrackList:
                self._Tracks = TrackList

            return Release

        Disc = Info.get('disc', None)

        if Disc:
            # This is a MusicBrainz entry.
            logging.debug(f'DiscID match: {Disc}')
            self._Sectors = Disc['sectors']
            self._Offsets = Disc.get('offset-list', [])
            self._Releases = Disc['release-list']
            processReleases(self._Releases, Info, DiscIDDisc)
            return

        CDStub = Info.get('cdstub', None)
        if CDStub:
            # This is a MusicBrainz CD stub.
            logging.debug(f'CD stub: {CDStub}')
            print(
                f'DiscID {DiscIDDisc.id} not found and no releases, consider '
                'submitting to MusicBrainz'
            )
            print(f'URL: {DiscIDDisc.submission_url}')
            print(f'CDStub: {CDStub["artist"]} {CDStub["title"]}')
            self._Artist = CDStub['artist']
            self._Title = CDStub['title']
            self._Barcode = CDStub.get('barcode', None)
            if self._Barcode == 'None':
                self._Barcode = None
            return

        ReleaseList = Info.get('release-list', None)
        if ReleaseList:
            # This is a MusicBrainz release list.
            logging.debug(f'Release list: {ReleaseList}')
            self._Releases = ReleaseList
            Release = processReleases(self._Releases, Info, DiscIDDisc)
            print(
                f'DiscID {DiscIDDisc.id} not found, consider submitting to '
                'MusicBrainz'
            )
            print(f'URL: {DiscIDDisc.submission_url}')
            print(f'Release ID: {Release["id"]}')
            print(f'Release title: {Release["title"]}')
            return

        ID = Info.get('id', None)
        if ID:
            def processValue(Key: str):
                Result = Info.get(Key, None)
                if Result == 'None':
                    return None
                return Result

            # This is a disc info cache entry.
            logging.debug(f'Cached info: {Info}')
            self._ID = ID
            self._Sectors = Info.get('sectors')
            self._Offsets = Info.get('offsets')
            self._Date = processValue('date')
            self._Artists = Info.get('artists')
            self._Title = Info.get('title')
            self._Barcode = processValue('barcode')
            self._Tracks = [
                TrackInfo(self, Track) for Track in Info.get('tracks')
            ]
            self._DiscNum = processValue('discnum')
            return

    @property
    def ID(self) -> str:
        return self._ID

    @property
    def Date(self) -> str:
        return self._Date

    @property
    def Title(self) -> str:
        return self._Title

    @property
    def Barcode(self):
        return self._Barcode

    @property
    def Artists(self) -> List[str]:
        return self._Artists

    @property
    def Tracks(self) -> List[TrackInfo]:
        return self._Tracks

    @property
    def Sectors(self) -> str:
        return self._Sectors

    @property
    def Offsets(self) -> List[str]:
        return self._Offsets

    @property
    def DiscNum(self):
        return self._DiscNum

    def __repr__(self) -> str:
        return (
            f'Disc ID: {self.ID} Title: {self.Title} '
            f'DiscNum: {self.DiscNum} Barcode: {self.Barcode} '
            f'Date: {self.Date} Sectors: {self.Sectors} - {self.Artists} - '
            f'{self.Tracks} Offsets: {self.Offsets}'
        )

    def __eq__(self, Other):
        return (
            self.ID == Other.ID and
            self.Date == Other.Date and
            self.Title == Other.Title and
            self.Barcode == Other.Barcode and
            self.Artists == Other.Artists and
            self.Tracks == Other.Tracks and
            self.Sectors == Other.Sectors and
            self.Offsets == Other.Offsets and
            (
                self.DiscNum == Other.DiscNum or
                (self.DiscNum is None and Other.DiscNum is None)
            )
        )

class MusicBrainz:
    def __init__(
            self,
            Config: config.Config
    ):
        self._Config = Config['musicbrainz']
        self._Authenticated = False
        self.authenticate()
        mb.set_useragent('dartt', '0.0.1', 'dag@obbligato.org')

    def authenticate(
            self
    ):
        User= self._Config.get('user', None)

        if User:
            PassCmd = self._Config['password_cmd']

            Cmd = sh.Command(
                PassCmd[0]
            )

            Password = Cmd(
                *PassCmd[1:]
            )

            mb.auth(User, Password)

    def getDiscInfo(
            self,
            Disc: discid.Disc
    ) -> DiscInfo:
        logging.debug(f'Querying musicbrainz for discid: {Disc}')

        Includes = ['artist-credits', 'recordings', 'release-groups']
        try:
            Releases = mb.get_releases_by_discid(
                Disc.id,
                toc=Disc.toc_string,
                includes=Includes
            )
            return DiscInfo(Releases, Disc)

        except mb.WebServiceError as Error:
            logging.error(f'Musicbrainz error:: {Error}')
            raise Error


def discInfoIsComplete(DiscInf: dict) -> bool:
    Keys = [
        'id', 'title', 'barcode', 'artists', 'date', 'sectors', 'offsets',
        'discnum', 'tracks'
    ]

    if any(map(lambda Key: Key not in DiscInf, Keys)):
        return False

    TrackKeys = ['number', 'length', 'recording']
    RecordingKeys = ['id', 'title', 'artist-credit-phrase', 'length']

    for Track in DiscInf['tracks']:
        if any(map(lambda Key: Key not in Track, TrackKeys)):
            return False
        if any(map(lambda Key: Key not in Track['recording'], RecordingKeys)):
            return False

    return True


def discInfoToDict(DiscInf: DiscInfo):
    DiscInfoDict = {
        'id': DiscInf.ID,
        'title': DiscInf.Title,
        'barcode': DiscInf.Barcode or 'None',
        'artists': DiscInf.Artists,
        'date': DiscInf.Date or 'None',
        'sectors': DiscInf.Sectors,
        'offsets': DiscInf.Offsets,
        'discnum': DiscInf.DiscNum or 'None',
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
            } for Track in DiscInf.Tracks
        ],
    }
    return DiscInfoDict


def getDiscInfoFromDict(Info: dict):
    assert Info, 'No dict for disc info'
    return DiscInfo(Info)


def discIDToDict(DiscID: discid.Disc):
    DiscIDDict = {
        'id': DiscID.id,
        'freedb_id': DiscID.freedb_id,
        'submission_url': DiscID.submission_url,
        'toc_string': DiscID.toc_string,
        'first_track_num': DiscID.first_track_num,
        'last_track_num': DiscID.last_track_num,
        'sectors': DiscID.sectors,
        'mcn': DiscID.mcn or '',
        'tracks': [
            {
                'number': Track.number,
                'offset': Track.offset,
                'sectors': Track.sectors,
                'seconds': Track.seconds,
                'isrc': Track.isrc or '',
            } for Track in DiscID.tracks
        ],
    }
    return DiscIDDict


def getDiscIDFromDict(Info: dict):
    return discid.put(
        Info['first_track_num'],
        Info['last_track_num'],
        Info['sectors'],
        [Track['offset'] for Track in Info['tracks']]
    )


def isDiscIDEqual(A: discid.Disc, B: discid.Disc):
    if A.id != B.id:
        return False
    if A.freedb_id != B.freedb_id:
        return False
    if A.submission_url != B.submission_url:
        return False
    if A.toc_string != B.toc_string:
        return False
    if A.first_track_num != B.first_track_num:
        return False
    if A.last_track_num != B.last_track_num:
        return False
    if A.sectors != B.sectors:
        return False
    if A.mcn != B.mcn:
        return False
    if len(A.tracks) != len(B.tracks):
        return False
    for NewTrack, BTrack in zip(A.tracks, B.tracks):
        if NewTrack.number != BTrack.number:
            return False
        if NewTrack.offset != BTrack.offset:
            return False
        if NewTrack.sectors != BTrack.sectors:
            return False
        if NewTrack.seconds != BTrack.seconds:
            return False
        if NewTrack.isrc != BTrack.isrc:
            return False
    return True
