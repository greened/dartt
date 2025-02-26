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

import copy
from dataclasses import dataclass
import functools
from pathlib import Path
import shutil
from typing import Callable, Dict, Iterable, List, Sequence, Type
import pytest

from dartt.audiocd import AudioCD
from dartt.config import Config
import dartt.browser as browser

class InputLoopCounter:
    """Provide a certain input for some number of input iterations, then change
    it."""
    def __init__(
            self,
            FirstInput: str,
            SecondInput: str,
            Count: int
    ):
        """Construct an InputLoopCounter

        :param FirstInput: Input to return Count times
        :param SecondInput: Input to return after iterating Count times
        :param Count: The number of times to return FirstInput
        :returns: An InputLoopCounter

        """
        self._Value = 0
        self._Count = Count
        self._FirstInput = FirstInput
        self._SecondInput = SecondInput

    @property
    def value(
            self
    ):
        return self._Value

    def generateInput(
            self
    ) -> str:
        """Return input to be consumed, based on the number of times the input
        loop has iterated.

        :returns: The generated input

        """
        self._Value += 1
        return (
            self._FirstInput if self._Value <= self._Count
            else self._SecondInput
        )

    def validate(
            self
    ):
        """Perform test validating after input loop execution.

        :returns: Nothing

        """
        # We return FirstInput _Count times, then one more for the SecondInput.
        assert self.value == self._Count + 1

@pytest.fixture
def inputLoopCounterFactory(
        request
) -> Callable[[str, str, str], InputLoopCounter]:
    """ Return a factory to create an InputLoopCounter.

    :param request: A pytest request object
    :returns: An InputLoopCounter factory

    """
    def makeInputLoopCounter(
            FirstInput: str,
            SecondInput: str,
            Count: int
    ) -> InputLoopCounter:
        """ Create an InputLoopCounter.

        :param FirstInput: The input string to return Count times
        :param SecondInput: The input string to return after Count times
        :param Count: The number of times to return FirstInput
        :returns: An InputLoopCounter

        """
        return InputLoopCounter(FirstInput, SecondInput, Count)

    return makeInputLoopCounter

class InputSequence:
    """Provide a set series of input values."""
    def __init__(
            self,
            Input: Sequence[str],
    ):
        """Construct an InputSequence

        :param Input: Sequence of inputs to generate
        :returns: An InputSequence

        """
        self._Input = Input

    def generateInput(
            self
    ) -> str:
        """Return input to be consumed, based on the given sequence.

        :returns: The generated input

        """
        assert len(self._Input) > 0
        Value = self._Input.pop(0) + '\n'
        print(f'Generating input "{Value}"')
        return Value

    def validate(
            self
    ):
        """Perform test validating after input loop execution.

        :returns: Nothing

        """
        assert len(self._Input) == 0

@pytest.fixture
def inputSequenceFactory(
        request
) -> Callable[[Sequence[str]], InputSequence]:
    """ Return a factory to create an InputSequence.

    :param request: A pytest request object
    :returns: An InputSequence factory

    """
    def makeInputSequence(
            Input: Sequence[str]
    ) -> InputSequence:
        """ Create an InputSequence.

        :param Input: A sequence of input to generate
        :returns: An InputSequence

        """
        return InputSequence(Input)

    return makeInputSequence

@pytest.fixture
def configFactory(
        monkeypatch,
        tmp_path,
        request
) -> Callable[[dict], Config]:
    """ Return a factory to create a Config.

    :param monkeypatch: A monkeypatcher
    :param tmp_path: A pytest tmp_path object
    :param request: A pytest request object
    :returns: A Config factory

    """
    DefaultConfig = {
        'musicbrainz': {
            'user': 'dartt',
            'password_cmd': ["pass", "musicbrainz.org/password"],
        },
        'base_output_dir': str(tmp_path / 'home/me'),
        'audio': {
            'quality': 'Very High',
            'archiver': '/usr/bin/cdparanoia',
            'ripper': '/usr/bin/cdparanoia',
            'ripper_delay': '0',
            'ripper_args': [],
            'archive_output_dir': str(tmp_path / 'home/me/archive/audio'),
            'transcoder': '/usr/bin/flac',
            'transcode_output_dir': str(tmp_path / 'home/me/music'),
            'tagger': '/usr/bin/metaflac',
        },
        'video': {
            'quality': 'Very High',
            'ripper': 'makemkvcon',
            'archive_output_dir': str(tmp_path / 'home/me/archive/video'),
            'transcoder': 'HandbrakeCLI',
            'tv': {
                'transcode_output_dir': str(tmp_path / 'home/me/movies'),
            },
            'movies': {
                'transcode_output_dir': str(tmp_path / 'home/me/tv'),
            }
        }
    }

    def makeConfig(ConfigDict: dict = DefaultConfig) -> Config:
        """ Create an InputSequence.

        :param ConfigDict: A dict of config values
        :returns: A Config

        """
        with monkeypatch.context() as M:
            # Force the config to not exist.
            M.setattr('pathlib.Path.exists', lambda _: False)

            # Use a fake home directory.
            HomeDir = tmp_path / 'home'
            HomeDir.mkdir(exist_ok=True)
            M.setattr('pathlib.Path.home', lambda: HomeDir)

            # Do not prompt for config values.
            M.setattr('builtins.input', lambda _: 'n')

            NewConfig = Config()

        NewConfig._items.update(ConfigDict)
        return NewConfig

    return makeConfig

class MockMB:
    @classmethod
    def releaseID(
            cls
    ):
        return 'release-id'

    @classmethod
    def releaseTitle(
            cls
    ):
        return 'A Great Release ; A Sunny Day'

    @classmethod
    def releaseDate(
            cls
    ):
        return 'Yesterday'

    @classmethod
    def releaseBarcode(
            cls
    ):
        return 'ba7c0de'

    @classmethod
    def releaseDiscNum(
            cls
    ):
        return '1'

    @classmethod
    def releaseDiscNumTitle(
            cls
    ):
        return 'Multi Disc 1'

    @classmethod
    def releaseSectors(
            cls
    ):
        return 140

    @classmethod
    def releaseOffsets(
            cls
    ):
        return [0, 20, 50, 90]

    @classmethod
    def releaseArtists(
            cls
    ):
        return ['A. Great Artist / AGA', 'Her Band / HB']

    @classmethod
    def releaseTracks(
            cls
    ):
        return [
            {
                'number': 0,
                'length': 20,
                'recording': {
                    'id': 't0',
                    'length': 20,
                    'title': 'Track 0',
                    'artist-credit-phrase': 'AGA & Her Band / AGAHB',
                },
            },
            {
                'number': 1,
                'length': 30,
                'recording': {
                    'id': 't1',
                    'length': 30,
                    'title': 'Track 1 / Track A',
                    'artist-credit-phrase': 'AGA & Her Band',
                },
            },
            {
                'number': 2,
                'length': 40,
                'recording': {
                    'id': 't2',
                    'length': 40,
                    'title': 'Track 2',
                    'artist-credit-phrase': 'AGA & Her Band',
                },
            },
            {
                'number': 3,
                'length': 50,
                'recording': {
                    'id': 't3',
                    'length': 50,
                    'title': 'Track 3',
                    'artist-credit-phrase': 'AGA & Her Band',
                },
            }
        ]

    @classmethod
    def releaseID2(
            cls
    ):
        return cls.releaseID() + '-2'

    @classmethod
    def releaseTitle2(
            cls
    ):
        return cls.releaseTitle() + ' Part 2'

    @classmethod
    def releaseBarcode2(
            cls
    ):
        return cls.releaseBarcode() + '2'

    @classmethod
    def releaseDiscNum2(
            cls
    ):
        return '2'

    @classmethod
    def releaseDiscNumTitle2(
            cls
    ):
        return 'Multi Disc 2'

    @classmethod
    def releaseSectors2(
            cls
    ):
        return 310

    @classmethod
    def releaseOffsets2(
            cls
    ):
        return [0, 20, 50, 90, 140, 210]

    @classmethod
    def releaseTracks2(
            cls
    ):
        return copy.deepcopy(cls.releaseTracks()) + [
            {
                'number': 4,
                'length': 80,
                'recording': {
                    'id': 't4',
                    'length': 80,
                    'title': 'Track 4',
                    'artist-credit-phrase': 'AGA & Her Band',
                },
            },
            {
                'number': 5,
                'length': 100,
                'recording': {
                    'id': 't5',
                    'length': 100,
                    'title': 'Track 5',
                    'artist-credit-phrase': 'AGA & Her Band / AGAHB',
                },
            },
        ]

    @classmethod
    def stubTracks(
            cls
    ):
        return [
            {
                'title': 'Track 0',
            },
            {
                'title': 'Track 1',
            },
            {
                'title': 'Track 2',
            },
            {
                'title': 'Track 3',
            }
        ]

    def __init__(
            self
    ):
        self._Releases = [
            {
                'id': self.releaseID(),
                'title': self.releaseTitle(),
                'date': self.releaseDate(),
                'barcode': self.releaseBarcode(),
                'artist-credit': [
                    {
                        'artist': {
                            'name': self.releaseArtists()[0],
                        },
                    },
                    'and',
                    {
                        'artist': {
                            'name': self.releaseArtists()[1],
                        },
                    },
                ],
                'medium-list': [
                    {
                        'format': 'CD',
                        'track-list': self.releaseTracks(),
                        'position': '1',
                        'title': self.releaseDiscNumTitle(),
                        'disc-list': [
                            {
                                'id': 'disc1',
                            },
                        ],
                    }
                ],
            }
        ]

        self._Disc = {
            'disc': {
                'sectors': self.releaseSectors(),
                'offset-list': self.releaseOffsets(),
                'offset-count': 2,
                'release-list': self._Releases
            }
        }

        self._ReleaseList = {
            'release-list': copy.deepcopy(self._Releases)
        }
        self._ReleaseList['release-list'].append(
            {
                'id': self.releaseID2(),
                'title': self.releaseTitle2(),
                'date': self.releaseDate(),
                'barcode': self.releaseBarcode2(),
                'artist-credit': [
                    {
                        'artist': {
                            'name': self.releaseArtists()[0],
                        },
                    },
                    'and',
                    {
                        'artist': {
                            'name': self.releaseArtists()[1],
                        },
                    },
                ],
                'medium-list': [
                    {
                        'format': 'CD',
                        'position': '2',
                        'title': self.releaseDiscNumTitle2(),
                        'disc-list': [
                            {
                                'id': 'disc2',
                            },
                        ],
                        'track-list': self.releaseTracks2()
                    }
                ],
            }
        )

        self._ReleaseListMultiMedia = {
            'release-list': copy.deepcopy(self._Releases)
        }
        self._ReleaseListMultiMedia['release-list'][0]['medium-list'] += (
            copy.deepcopy(self._ReleaseList['release-list'][1]['medium-list'])
        )

        self._ReleasesMissingData = copy.deepcopy(self._Releases)
        self._ReleasesMissingData[0]['barcode'] = None
        self._ReleasesMissingData[0]['date'] = None

        self._DiscMissingData = copy.deepcopy(self._Disc)
        self._DiscMissingData['disc']['release-list'] = self._ReleasesMissingData

        self._DiscMultiDisc = copy.deepcopy(self._Disc)
        self._DiscMultiDisc['disc']['release-list'] = (
            copy.deepcopy(self._ReleaseListMultiMedia['release-list'])
        )

        self._DiscCDStub = {
            'cdstub': {
                'id': self.releaseID(),
                'title': self.releaseTitle(),
                'artist': self.releaseArtists()[0],
                'track-list': self.stubTracks(),
            }
        }

    @property
    def info(
            self
    ) -> dict:
        return self._Disc

    @property
    def multiinfo(
            self
    ) -> dict:
        return self._ReleaseList

    @property
    def multimedia(
            self
    ) -> dict:
        return self._ReleaseListMultiMedia

    @property
    def infoMissingData(
            self
    ) -> dict:
        return self._DiscMissingData

    @property
    def infoMultiDisc(
            self
    ) -> dict:
        return self._DiscMultiDisc

    @property
    def infoCDStub(
            self
    ) -> dict:
        return self._DiscCDStub

@pytest.fixture
def MBFactory(
        request
) -> Callable[[], MockMB]:
    def makeMB() -> MockMB:
        return MockMB()

    return makeMB

@dataclass
class MockDiscIDTrack:
    number: int
    offset: int
    sectors: int
    seconds: int
    isrc: str

    @property
    def length(self):
        return self.sectors

class MockDiscID:
    def __init__(self, IncludeOptional=True, ID='frobnitz'):
        self._ID = ID
        self._FreeDBID = 'freefrobnitz'
        self._URL = 'file:///some/bogus/file'
        self._TOC = 'weevoo'
        self._MCN = 'XBAZQUUX' if IncludeOptional else None
        self._Tracks = [
            MockDiscIDTrack(Number, Offset, Sectors, Seconds, ISrc)
            for Number, Offset, Sectors, Seconds, ISrc in zip(
                range(1, 13),
                [0, 10, 20, 450, 3342, 3389, 5834, 8449, 10234, 13948, 18003,
                 20349],
                [323, 342, 3394, 2230, 3304, 39885, 8943, 349, 8944, 7544,
                 66854, 3382],
                [23, 449, 594, 54, 339, 684, 342, 154, 285, 684, 899, 342],
                ['foo' if IncludeOptional else None,
                 'bar' if IncludeOptional else None,
                 'baz' if IncludeOptional else None,
                 'quux' if IncludeOptional else None,
                 'swiple' if IncludeOptional else None,
                 'urgh' if IncludeOptional else None,
                 'hmn' if IncludeOptional else None,
                 'yeurgh' if IncludeOptional else None,
                 'toc' if IncludeOptional else None,
                 'daz' if IncludeOptional else None,
                 'frob' if IncludeOptional else None,
                 'nitz' if IncludeOptional else None]
            )
        ]

    @property
    def id(self):
        return self._ID

    @property
    def freedb_id(self):
        return self._FreeDBID

    @property
    def submission_url(self):
        return self._URL

    @property
    def toc_string(self):
        return self._TOC

    @property
    def first_track_num(self):
        return 1

    @property
    def last_track_num(self):
        return 12

    @property
    def sectors(self):
        return functools.reduce(lambda x, y: x + y,
                                map(lambda Track: Track.sectors, self.tracks))

    @property
    def offsets(self):
        return [
            offset for offset in map(lambda Track: Track.offset, self.tracks)
        ]

    @property
    def mcn(self):
        return self._MCN

    @property
    def tracks(self):
        return self._Tracks

@pytest.fixture
def DiscIDFactory(
        request
) -> Callable[[], MockDiscID]:
    def makeDiscID(IncludeOptional=True, ID='frobnitz') -> MockDiscID:
        return MockDiscID(IncludeOptional, ID)

    return makeDiscID

class MockDevice:
    def __init__(
            self,
            Name: str,
            Node: str,
            Type: str
    ):
        if Type == 'CD':
            self._Properties = {
                'ID_CDROM_MEDIA': '1',
                'ID_CDROM_MEDIA_CD': '1',
                'ID_CDROM_MEDIA_SESSION_COUNT': '1',
                'ID_CDROM_MEDIA_TRACK_COUNT': '21',
                'ID_CDROM_MEDIA_TRACK_COUNT_AUDIO': '21',
            }
        elif Type == 'DVD':
            self._Properties = {
                'ID_CDROM_MEDIA': '1',
                'ID_CDROM_MEDIA_DVD': '1',
                'ID_CDROM_MEDIA_SESSION_COUNT': '21',
                'ID_CDROM_MEDIA_STATE': 'complete',
                'ID_CDROM_MEDIA_TRACK_COUNT': '1',
                'ID_CDROM_MEDIA_TRACK_COUNT_DATA': '1',
                'ID_FS_APPLICATION_ID': 'DVDAfterEdit',
                'ID_FS_BLOCKSIZE': '2048',
                'ID_FS_LABEL': 'A_GOOD_MOVIE',
                'ID_FS_LABEL_ENC': 'A_GOOD_MOVIE',
                'ID_FS_LOGICAL_VALUE_ID': 'A_GOOD_MOVIE',
                'ID_FS_TYPE': 'udf',
                'ID_FS_USAGE': 'filesystem',
                'ID_FS_UUID': '33fe932d00000000',
                'ID_FS_UUID_ENC': '33fe932d00000000',
                'ID_FS_VERSION': '1.02',
                'ID_FS_VOLUME_ID': 'A_GOOD_MOVIE',
                'ID_FS_VOLUME_SET_ID': '33fe932d',
            }
        elif Type == 'BD':
            self._Properties = {
                'ID_CDROM_MEDIA': '1',
                'ID_CDROM_MEDIA_BD': '1',
                'ID_CDROM_MEDIA_SESSION_COUNT': '21',
                'ID_CDROM_MEDIA_STATE': 'complete',
                'ID_CDROM_MEDIA_TRACK_COUNT': '1',
                'ID_CDROM_MEDIA_TRACK_COUNT_DATA': '1',
                'ID_FS_APPLICATION_ID': 'APPLICATION_ID',
                'ID_FS_BLOCKSIZE': '2048',
                'ID_FS_LABEL': 'Another_Good_Movie',
                'ID_FS_LABEL_ENC': 'Another_Good_Movie',
                'ID_FS_LOGICAL_VALUE_ID': 'Another_Good_Movie',
                'ID_FS_TYPE': 'udf',
                'ID_FS_USAGE': 'filesystem',
                'ID_FS_UUID': '33fe932d91fa3de2',
                'ID_FS_UUID_ENC': '33fe932d91fa3de2',
                'ID_FS_VERSION': '2.50',
                'ID_FS_VOLUME_ID': 'Another_Good_Movie',
                'ID_FS_VOLUME_SET_ID': '33FE932D91fA3DE2_VOLUME_SET_ID',
            }
        else:
            self._Properties = {}

        self._Properties['ID_CDROM'] = '1'
        self._SysName = Name
        self._DeviceNode = Node

    @property
    def properties(
            self
    ) -> Dict[str, str]:
        return self._Properties

    def keys(
            self
    ) -> Iterable[str]:
        return self._Properties.keys()

    @property
    def sys_name(
            self
    ) -> str:
        return self._SysName

    @property
    def device_node(
            self
    ) ->str:
        return self._DeviceNode

    @property
    def action(
            self
    ) -> str:
        return 'change'

    @property
    def subsystem(
            self
    ) -> str:
        return 'block'

    def device_type(
            self
    ) -> str:
        return 'block'

@pytest.fixture
def deviceFactory(
        request
) -> Callable[[Sequence[str]], MockDevice]:
    def makeDevice(
            Name: str,
            Node: str,
            DiscType: str
    ) -> MockDevice:
        return MockDevice(Name, Node, DiscType)

    return makeDevice

class MockDevices:
    def __init__(
            self,
            Names: Sequence[str],
            Nodes: Sequence[str],
            Type: str
    ):
        self._Names = Names
        self._Nodes = Nodes
        self._Type = Type

    def match(self, **kwargs):
        return [ MockDevice(Name, Node, self._Type)
                 for Name, Node in zip(self._Names, self._Nodes) ]

@pytest.fixture
def devicesFactory(
        request
) -> Callable[[Sequence[str]], MockDevices]:
    def makeDevices(
            Names: Sequence[str],
            Nodes: Sequence[str],
            DiscType: str
    ) -> MockDevices:
        return MockDevices(Names, Nodes, DiscType)

    return makeDevices

@pytest.fixture
def commandFactory(
        request
) -> Callable[[str, str], Type]:
    def makeCommand(Command: str, Output: str) -> Type:
        class MockCommand:
            def __init__(self, Cmd: str):
                self._Cmd = Cmd
                self._Output = Output

            def __call__(self, *Args) -> str:
                return self._Output

        return MockCommand

    return makeCommand

class MockCDParanoiaCommand:
    def __init__(self):
        self._ExtraArgs = None

    def setExtraArgs(self, Args: list):
        self._ExtraArgs = Args
        return self

    def run(self, CDTracks, Args):
        if '-o' in Args:
            assert self._ExtraArgs, "Extra args not passed to ripper"
            assert len(self._ExtraArgs) == 2, "Wrong number of extra args"
        else:
            assert not self._ExtraArgs, \
                "Extra args unexpectedly passed to ripper command"

        if '--batch' in Args:
            for Track in CDTracks:
                File = Path.cwd() / f'track{Track.Number:02}.cdda.wav'
                print(f'Ripping to {File}')
                File.touch()
            return

        TrackNum = Args[1]
        OutFileName = Args[2]

        if TrackNum == '1-':
            # Ripping disc-at-once.
            File = Path(OutFileName)
            File.touch()
            return

        if TrackNum == '-o':
            assert TrackNum == self._ExtraArgs[0]
            assert OutFileName == self._ExtraArgs[1]

            TrackNum = Args[3]
            OutFileName = Args[4]

        for Track in CDTracks:
            if str(Track.Number) == str(TrackNum):
                File = Path.cwd() / f'track{Track.Number:02}.cdda.wav'
                print(f'Ripping to {File}')
                File.touch()

    def runDiscAtOnce(self, CD: AudioCD, Args: Sequence[str]):
        assert len(Args) == 3

        TrackNum = Args[1]
        OutFileName = Args[-1]

        assert TrackNum == '1-'

        # Ripping disc-at-once.
        File = Path(OutFileName)
        File.touch()
        return


@pytest.fixture
def CDParanoiaCommandFactory(
        request
) -> Callable[[], MockDiscID]:
    def makeCommand() -> MockCDParanoiaCommand:
        return MockCDParanoiaCommand()

    return makeCommand


class MockFlacCommand:
    def run(self, Args):
        assert Args[1] == '--best'
        InputFile = Path(Args[2])
        assert Args[3] == '-o'
        OutputFile = Path(Args[4])
        print(f'Transcoding {InputFile} -> {OutputFile}')
        InputFile.parent.mkdir(parents=True, exist_ok=True)
        OutputFile.parent.mkdir(parents=True, exist_ok=True)
        InputFile.touch()
        OutputFile.touch()


@pytest.fixture
def FlacCommandFactory(
        request
) -> Callable[[], MockDiscID]:
    def makeCommand() -> MockFlacCommand:
        return MockFlacCommand()

    return makeCommand

class MockSplinterElement:
    def __init__(self, ID: browser.BrowserSearch, Name: str, Browser):
        self._Search = ID
        self._Name = Name
        self._Browser = Browser

    def __len__(self):
        return 1

    def is_empty(self):
        return False

    def fill(self, Text: str):
        self._Browser.log(
            (browser.BrowserCommand.FILL, self._Search, self._Name, Text)
        )

    def click(self):
        self._Browser.log(
            (browser.BrowserCommand.CLICK, self._Search, self._Name)
        )

    def select(self, Name: str):
        self._Browser.log(
            (browser.BrowserCommand.SELECT, self._Search, self._Name, Name)
        )

    def check(self):
        self._Browser.log(
            (browser.BrowserCommand.CHECK, self._Search, self._Name)
        )

class MockSplinterBrowser:
    def __init__(self, driver_name):
        pass

    def addLog(self, Log):
        self._Log = Log
        return self

    def visit(self, URL: str):
        pass

    def log(self, Item: tuple):
        self._Log.append(Item)

    def getLoc(self):
        return self._Log

    def find_by_id(self, Name: str):
        return MockSplinterElement(browser.BrowserSearch.ID, Name, self)

    def find_by_xpath(self, Name: str):
        return MockSplinterElement(browser.BrowserSearch.XPATH, Name, self)

@pytest.fixture
def SplinterBrowserFactory(
        request
) -> Callable[[str], MockDiscID]:
    def makeCommand(
            driver_name: str,
    ) -> MockSplinterBrowser:
        return MockSplinterBrowser(
            driver_name,
        )

    return makeCommand


class MockMetaFlacCommand:
    def run(self, Args: List, Tags: Dict[str, str]):
        if Args[1].startswith('--set-tag'):
            InputFile = Path(Args[-1])
            print(f'Tagging {InputFile}')
            for Arg in Args[1:-1]:
                Key, Value = Arg.partition('=')[::2]
                assert Key == '--set-tag'
                Key, Value = Value.partition('=')[::2]
                Tags[Key.strip()] = Value.strip()
            InputTagFile = InputFile.parent / (InputFile.name + '.tags')
            InputTagFile.touch()
            with open(InputTagFile, 'w') as TagFile:
                for Key, Value in Tags.items():
                    print(f'Writing {Key}={Value} to temp tagfile {InputTagFile}')
                    TagFile.write(f'{Key}={Value}\n')
        else:
            assert Args[1].startswith('--export-tags-to')
            TagPath = Path(Args[1].partition('=')[-1])
            InputFile = Path(Args[-1])
            assert InputFile.exists()
            InputTagFile = InputFile.parent / (InputFile.name + '.tags')
            print(f'Exporting {InputTagFile} to {TagPath}')
            if InputTagFile.exists():
                print(f'Copying {InputTagFile} to {TagPath}')
                shutil.copyfile(InputTagFile, TagPath)
            else:
                print(f'Touching {TagPath}')
                TagPath.touch()


@pytest.fixture
def MetaFlacCommandFactory(
        request
) -> Callable[[], MockMetaFlacCommand]:
    def makeCommand() -> MockFlacCommand:
        return MockMetaFlacCommand()

    return makeCommand
