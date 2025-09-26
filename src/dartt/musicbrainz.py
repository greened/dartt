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
import pprint
import sh
import time
from typing import List

import dartt.browser as browser
from dartt.browser import BrowserCommand, BrowserSearch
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
            f'ID {self.ID} {type(self.ID)}\nTrack {self.Number} '
            f'{type(self.Number)}\n{self.Title} {type(self.Title)}\n'
            f'{self.Artist} {type(self.Artist)}\nLength: {self.Length} '
            f'{type(self.Length)}\n'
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
            Config: dict,
            Sectors: int,
            Offsets: list,
            ID: str,
            Date: str,
            Artists: list,
            Title: str,
            Tracks: list,
            Barcode: str,
            DiscNum: int,
            DiscNumTitle: str,
    ):
        self._Sectors = Sectors
        self._Offsets = Offsets
        self._ID = ID
        self._Date = Date
        self._Artists = Artists
        self._Title = Title
        self._Tracks = [TrackInfo(self, Track) for Track in Tracks]
        self._Barcode = Barcode
        self._DiscNum = DiscNum
        self._DiscNumTitle = DiscNumTitle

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

    @property
    def DiscNumTitle(self):
        return self._DiscNumTitle

    def __repr__(self) -> str:
        return (
            f'Disc ID: {self.ID} {type(self.ID)}\nTitle: {self.Title} '
            f'{type(self.Title)}\nDiscNum: {self.DiscNum} {type(self.DiscNum)}\n'
            f'DiscNumTitle: {self.DiscNumTitle} {type(self.DiscNumTitle)}\n'
            f'Barcode: {self.Barcode} {type(self.Barcode)}\nDate: {self.Date} '
            f'{type(self.Date)}\nSectors: {self.Sectors} {type(self.Sectors)}\n'
            f'{self.Artists} {type(self.Artists)}\n{self.Tracks} '
            f'{type(self.Tracks)}\nOffsets: {self.Offsets} {type(self.Offsets)}\n'
            f'Num: {self._DiscNum} {type(self._DiscNum)}\n'
            f'NumTitle: {self._DiscNumTitle} {type(self._DiscNumTitle)}\n'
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
            ) and
            (
                self.DiscNumTitle == Other.DiscNumTitle or
                (self.DiscNumTitle is None and Other.DiscNumTitle is None)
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

    @classmethod
    def loginCommands(cls, Config: dict):
        User = Config.get('user', None)
        if not User:
            return []

        PassCmd = Config.get('password_cmd', None)
        if PassCmd:
            Cmd = sh.Command(PassCmd[0])
            print(f'Cmd {Cmd}')
            Password = Cmd(*PassCmd[1:])
            print(f'Password {Password}')
        else:
            Password = Config.get('password', None)
        if not Password:
            return []

        return [
            (BrowserCommand.FILL, BrowserSearch.ID, 'id-username', User),
            (BrowserCommand.FILL, BrowserSearch.ID, 'id-password', Password),
            # Remember me checkbox
            (BrowserCommand.CHECK,
             BrowserSearch.XPATH,
             '/html/body/div[2]/form/div[3]/label/input'),
            # Login button
            (BrowserCommand.CLICK,
             BrowserSearch.XPATH,
             '/html/body/div[3]/form/div[4]/span'),
        ]

    def _login(self, Browser: browser.Browser):
        Username = Browser.getElementByID('id-username')
        if not Username:
            return

        Actions = self.loginCommands(self._Config)

        if Actions:
            Browser.doActions(Actions)

    def _submitRelease(self, DiscID: discid.Disc, Release: dict):
        Browser = browser.Browser(self._Config)
        Actions = [
            (BrowserCommand.FILL,
             BrowserSearch.ID,
             'id-filter-release.query',
             Release['id'])
        ]

        Browser.browse(
            DiscID.submission_url,
            Actions,
            lambda Browser: self._login(Browser)
        )

        if utils.yesno('Submitted'):
            return

    @classmethod
    def CDStubCommands(cls, Title: str, Artist: str, Tracks: list):
        return [
            (BrowserCommand.CLICK, BrowserSearch.ID, 'ui-id-1'), # Release info tab
            # Title field
            (BrowserCommand.FILL,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[1]/td[2]/table/tbody/tr/td/input',
             Title),
            # Artist field
            (BrowserCommand.FILL,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[3]/td[2]/div/div[1]/input',
             Artist),
            # Primary type dropdown
            (BrowserCommand.SELECT,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[11]/td[2]/select',
             # 1 - Album
             '1'),
            # Status dropdown
            (BrowserCommand.SELECT,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[13]/td[2]/select',
             # 1 - Official
             '1'),
            # Language dropdown
            (BrowserCommand.SELECT,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[14]/td[2]/select',
             # 120 - English
             '120'),
            # Script dropdown
            (BrowserCommand.SELECT,
             BrowserSearch.XPATH,
             '/html/body/div[2]/div/div[1]/div[1]/fieldset[1]/table/tbody/tr[15]/td[2]/select',
             # 28 - Latin
             '28'),
            (BrowserCommand.CLICK, BrowserSearch.ID, 'ui-id-3'), # Tracklist tab
            (BrowserCommand.CLICK, BrowserSearch.ID, 'ui-id-11'), # CD stub tab
            # Release field ID: import-release
            (BrowserCommand.FILL,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[3]/table/tbody/tr[1]/td[2]/input',
             Title),
            # Artist field ID: import-artist
            (BrowserCommand.FILL,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[3]/table/tbody/tr[2]/td[2]/input',
             Artist),
            # Track count field ID: import-track-count
            (BrowserCommand.FILL,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[3]/table/tbody/tr[3]/td[2]/input',
             str(len(Tracks))),
            # Search button
            (BrowserCommand.CLICK,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[3]/table/tbody/tr[3]/td[3]/button'),
        ]

    @classmethod
    def CDStubReleaseCommands(cls):
        return [
            # Select found release.
            (BrowserCommand.CLICK,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[3]/div/a'),
            # Add medium button
            (BrowserCommand.CLICK,
             BrowserSearch.XPATH,
             '/html/body/div[5]/div[2]/div[4]/button[2]'),
        ]

    def _submitCDStub(self, DiscID: discid.Disc, CDStub: dict):
        Browser = browser.Browser(self._Config)
        Actions = self.CDStubCommands(
            CDStub['title'], CDStub['artist'], CDStub['track-list']
        )

        Browser.browse(
            'https://musicbrainz.org/release/add',
            Actions,
            lambda Browser: self._login(Browser)
        )

        # If we have one search result, use it.
        SearchResult = Browser.getElementByXPath('/html/body/div[6]/div[2]/div[3]/div')
        if SearchResult.is_empty():
            print('No search results')
        elif len(SearchResult) == 1:
            Actions = self.CDStubReleaseCommands()
            Browser.doActions(Actions)
        else:
            print('Multiple search results, pick one')

        if utils.yesno('Submitted'):
            return

    def getDiscInfo(
            self,
            DiscIDDisc: discid.Disc
    ) -> DiscInfo:
        logging.debug(f'Querying musicbrainz for discid: {DiscIDDisc}')

        Includes = ['artist-credits', 'recordings', 'release-groups']
        try:
            Info = mb.get_releases_by_discid(
                DiscIDDisc.id,
                toc=DiscIDDisc.toc_string,
                includes=Includes
            )
        except mb.WebServiceError as Error:
            logging.error(f'Musicbrainz error:: {Error}')
            raise Error

        logging.debug(f'MB info: {pprint.pformat(Info)}')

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

        def queryRelease(Releases: List, DiscIDDisc: discid.Disc):
            while True:
                ReleaseTitles = [Release['title'] for Release in Releases]
                Choice, Result = utils.menu(
                    f'DiscID {DiscIDDisc.id} has multiple releases, select one',
                    ReleaseTitles
                )
                Release = Releases[Choice]
                print('Chosen release:')
                printRelease(Release, Indent='  ')
                if utils.yesno('Process this release'):
                    return Release

        def findMedium(Media: List, Release: dict, DiscIDDisc: discid.Disc):
            for Count, Medium in enumerate(Media):
                if len(Medium['disc-list']) > 1:
                    print(f'{Medium["disc-list"]}')
                    raise RuntimeError('unexpected multiple discs in medium')

                DiscNum = Medium['position']
                DiscNumTitle = Medium.get('title', f'Disc {DiscNum}')

                if not Medium['disc-list']:
                    # No discs listed with this medium.  We won't be able to
                    # match one.
                    print('No discs for selected medium, cannot auto-select')
                    return None, None, None

                MediumDisc = Medium['disc-list'][0]
                if MediumDisc['id'] == DiscIDDisc.id:
                    DiscNumTitle = MediumDisc.get('title', DiscNumTitle)
                    return Medium, DiscNum, DiscNumTitle
            return None, None, None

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
                DiscNum = Medium['position']
                DiscNumTitle = Medium.get('title', f'Disc {DiscNum}')
                if utils.yesno('Process this medium'):
                    if len(Medium['disc-list']) == 1:
                        MediumDisc = Medium['disc-list'][0]
                        DiscNumTitle = MediumDisc.get('title', DiscNumTitle)
                    return Medium, DiscNum, DiscNumTitle

        def processReleases(
                Disc: dict, Sectors: int, Offsets: list, DiscIDDisc: discid.Disc
        ):
            Releases = Disc['release-list']

            Release = Releases[0]

            if len(Releases) != 1:
                Release = queryRelease(Releases, DiscIDDisc)

            ID = Release['id']
            Title = Release['title']
            Date = Release.get('date', None)
            ArtistCredits = Release['artist-credit']
            Artists = []
            for Artist in ArtistCredits:
                if isinstance(Artist, str):
                    continue
                Artists.append(Artist['artist']['name'])

            Barcode = Release.get('barcode', None)
            if Barcode == 'None':
                Barcode = None

            Media = Release['medium-list']
            Medium = Media[0]
            DiscNum = None
            DiscNumTitle = None
            if len(Media) != 1:
                logging.debug(f'Found multiple media')
                Medium = None

                # See if there's a match to the DiscID
                Medium, DiscNum, DiscNumTitle = findMedium(
                    Media,
                    Release,
                    DiscIDDisc
                )

                if not Medium:
                    Medium, DiscNum, DiscNumTitle = queryMedium(Media, Release)

                logging.debug(f'Selected disc {DiscNum} {DiscNumTitle}')

            TrackList = Medium['track-list']

            return DiscInfo(
                self._Config,
                Sectors,
                Offsets,
                ID,
                Date,
                Artists,
                Title,
                TrackList,
                Barcode,
                DiscNum,
                DiscNumTitle
            ), Release

        def processCDStub(Stub: dict):
            ID = Stub['id']
            Title = Stub['title']
            Date = None
            Artists = []
            Artists.append(Stub['artist'])
            Barcode = None

            TrackList = []
            for Number, Track in enumerate(Stub['track-list']):
                Track['number'] = Number+1
                Track['recording'] = {
                    'id': ID + "_track_" + str(Number+1),
                    'title': Track['title'],
                    'artist-credit-phrase': ' '.join(Artists),
                }
                TrackList.append(Track)

            DiscNum = None
            DiscNumTitle = None

            return DiscInfo(
                self._Config,
                DiscIDDisc.sectors,
                [Track.offset for Track in DiscIDDisc.tracks],
                ID,
                Date,
                Artists,
                Title,
                TrackList,
                Barcode,
                DiscNum,
                DiscNumTitle,
            )

        Disc = Info.get('disc', None)

        if Disc:
            # This is a MusicBrainz entry.
            logging.debug(f'DiscID match: {pprint.pformat(Disc)}')
            DiscInf, Release = processReleases(
                Disc, Disc['sectors'], Disc['offset-list'], DiscIDDisc
            )
            return DiscInf

        CDStub = Info.get('cdstub', None)
        if CDStub:
            # This is a MusicBrainz CD stub.
            logging.debug(f'CD stub: {CDStub}')
            print(
                f'DiscID {DiscIDDisc.id} not found and no releases, consider '
                'submitting CD stub to MusicBrainz'
            )
            print(f'URL: {DiscIDDisc.submission_url}')
            print(f'CDStub: {CDStub["artist"]} {CDStub["title"]}')
            if utils.yesno('Submit CD stub to MusicBrainz'):
                Browser = browser.Browser(self._Config)
                self._submitCDStub(DiscIDDisc, CDStub)
            return processCDStub(CDStub)

        ReleaseList = Info.get('release-list', None)
        if ReleaseList:
            # This is a MusicBrainz release list.
            logging.debug(f'Release list: {ReleaseList}')

            DiscInf, Release = processReleases(
                Info,
                DiscIDDisc.sectors,
                [Track.offset for Track in DiscIDDisc.tracks],
                DiscIDDisc
            )

            print(
                f'DiscID {DiscIDDisc.id} not found for release, consider '
                'submitting to MusicBrainz'
            )
            print(f'URL: {DiscIDDisc.submission_url}')
            print(f'Release ID: {DiscInf.ID}')
            print(f'Release title: {DiscInf.Title}')
            if utils.yesno('Submit DiscID to MusicBrainz'):
                self._submitRelease(DiscIDDisc, Release)
            return DiscInf

        ID = Info.get('id', None)
        if ID:
            def processValue(Key: str):
                Result = Info.get(Key, None)
                if Result == 'None':
                    return None
                return Result

            # This is a disc info cache entry.
            logging.debug(f'Cached info: {Info}')
            ID = ID
            Sectors = Info.get('sectors')
            Offsets = Info.get('offsets')
            Date = processValue('date')
            Artists = Info.get('artists')
            Title = Info.get('title')
            Barcode = processValue('barcode')
            Tracks = Info.get('tracks')
            DiscNum = processValue('discnum')

            return DiscInfo(
                self._Config,
                Sectors,
                Offsets,
                ID,
                Date,
                Artists,
                Title,
                Tracks,
                Barcode,
                DiscNum
            )


def discInfoIsComplete(DiscInf: dict) -> bool:
    Keys = [
        'id', 'title', 'barcode', 'artists', 'date', 'sectors', 'offsets',
        'discnum', 'discnumtitle', 'tracks'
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
        'discnumtitle': DiscInf.DiscNumTitle or 'None',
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


def getDiscInfoFromDict(Config: config.Config, Info: dict):
    assert Info, 'No dict for disc info'

    Barcode = Info['barcode']
    if Barcode == 'None':
        Barcode = None

    DiscNum = Info['discnum']
    if DiscNum == 'None':
        DiscNum = None

    DiscNumTitle = Info['discnumtitle']
    if DiscNumTitle == 'None':
        DiscNumTitle = None

    return DiscInfo(
        Config['musicbrainz'],
        Info['sectors'],
        Info['offsets'],
        Info['id'],
        Info['date'],
        Info['artists'],
        Info['title'],
        Info['tracks'],
        Barcode,
        DiscNum,
        DiscNumTitle,
    )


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
