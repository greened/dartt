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

from abc import ABC, abstractmethod
import copy
from dataclasses import dataclass
import functools
import itertools
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Any, Callable, Dict, Iterable, List, Sequence, Type
import xmltodict

from dartt.archiver import AudioArchiver, VideoArchiver
from dartt.audiocd import AudioCD
import dartt.browser as browser
from dartt.bluray import BluRay
import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack, VideoDisc, VideoTrack
from dartt.ripper import VideoRipper
from dartt.transcoder import AudioTranscoder, VideoTranscoder
import dartt.utils as utils


BDSIZE = 2*1024*1024*1024
BDBLKSIZE = 512


class MockTrack:
    def __init__(self, Title: str, Number: int, Length: int, ISrc: str):
        self._Title = Title
        self._Number = Number
        self._Length = Length
        self._ISrc = ISrc

    @property
    def Title(self) -> str:
        return self._Title

    @property
    def Number(self) -> int:
        return self._Number

    @property
    def Length(self) -> int:
        return self._Length

    @property
    def ISrc(self) -> str:
        return self._ISrc


class MockTracks:
    def __init__(self, Tracks: Sequence[MockTrack]):
        self._Tracks = Tracks

    @property
    def Tracks(self) -> Sequence[MockTrack]:
        return self._Tracks


def Release1Tracks() -> MockTracks:
    """Generate a MockTracks item for use in various fixtures.

    :returns: A MockTracks item with some test data.

    """
    return MockTracks([
        MockTrack(Title, Number, Length, ISrc)
        for Title, Number, Length, ISrc in [
                ('Track 0', 0, 2000, 'foo'),
                ('Track 1 / Track A', 1, 30, 'bar'),
                ('Track 2', 2, 4000, 'baz'),
                ('Track 3', 3, 5000, 'quux'),
        ]
    ])


def Release2Tracks() -> MockTracks:
    """Generate a MockTracks item for use in various fixtures.

    :returns: A MockTracks item with some alternative test data.

    """
    Tracks = Release1Tracks().Tracks
    Tracks.append([
        MockTrack(Title, Numnber, Length, ISrc)
        for Title, Number, Length, ISrc in [
                ('Track 4', 4, 8000, 'frob'),
                ('Track 5', 5, 10000, 'yeurgh'),
        ]
    ])
    return MockTracks(Tracks)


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
        FramesPerSecond = 75
        self._Tracks = [
            MockDiscIDTrack(
                Track.Number,
                Offset,
                Track.Length,
                Track.Length // FramesPerSecond,
                Track.ISrc if IncludeOptional else None,
            )
            for Track, Offset
            in zip(
                Release1Tracks().Tracks,
                itertools.accumulate(
                    [Track.Length for Track in Release1Tracks().Tracks]
                )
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
        return len(self._Tracks)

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


class MockFSTree(ABC):
    def __init__(self):
        pass

    @abstractmethod
    def make(self, Root: Path):
        pass

    @abstractmethod
    def rm(self):
        pass

    @abstractmethod
    def mountLoop(self, File: Path):
        pass

    @abstractmethod
    def getRoot(self) -> Path:
        pass


class MockBDTree(MockFSTree):
    def __init__(self, NoXML=False, SepChar='-', Suffix='Season 1'):
        super().__init__()
        self._NoXML = NoXML
        self._Dict = {
            'disclib': {
                '@xmlns': 'urn:BDA:bdmv;disclib',
                '@xmlns:xsi': 'http://www.w3.org/2001/XMLSchema-instance',
                '@xsi:schemaLocation': 'urn:BDA:bdmv;disclib disclib.xsd',
                'di:discinfo': {
                    '@xmlns:di': 'urn:BDA:bdmv;discinfo',
                    'di:title': {
                        'di:name': f'Fake BD {SepChar} {Suffix}',
                        'di:numSets': '4',
                        'di:setNumber': '1'
                    },
                    'di:description': {
                        'di:thumbnail': [
                            {
                                '@href': './Fake_BD_LRG.jpg',
                                '@size': '640x360'
                            },
                            {
                                '@href': './Fake_BD_SML.jpg',
                                '@size': '416x240'
                            }
                        ]
                    }
                }
            }
        }

    def hasXML(self) -> bool:
        return not self._NoXML

    def makeTree(self, BDRoot: Path):
        MetaDir = BDRoot / 'BDMV' / 'META' / 'DL'
        MetaDir.mkdir(parents=True)

        PlaylistDir = BDRoot / 'BDMV' / 'PLAYLIST'
        PlaylistDir.mkdir(parents=True)
        for Playlist in [
                '00000.mpls',
                '00001.mpls',
                '00002.mpls',
                '00003.mpls',
                '00004.mpls',
                '00005.mpls',
                '00006.mpls',
                '00007.mpls',
                '00008.mpls',
                '00010.mpls'
        ]:
            PlaylistPath = PlaylistDir / Playlist
            with open(PlaylistPath, 'w') as PlaylistFile:
                PlaylistFile.write(Playlist)

        StreamDir = BDRoot / 'BDMV' / 'STREAM'
        StreamDir.mkdir(parents=True)
        for Stream in [
                '00000.m2ts',
                '00001.m2ts',
                '00002.m2ts',
                '00003.m2ts',
                '00004.m2ts',
                '00101.m2ts',
                '00102.m2ts',
                '00103.m2ts',
                '00104.m2ts',
                '00105.m2ts'
                '00106.m2ts'
                '00501.m2ts'
                '00502.m2ts'
        ]:
            StreamPath = StreamDir / Stream
            with open(StreamPath, 'w') as StreamFile:
                StreamFile.write(Stream)

        AACSDir = BDRoot / 'AACS'
        AACSDir.mkdir(parents=True, exist_ok=True)
        with open(AACSDir / 'Content000.cer', 'w') as Cert:
            Cert.write('certificate\n')

        CertDir = BDRoot / 'CERTIFICATE'
        CertDir.mkdir(parents=True, exist_ok=True)
        with open(CertDir / 'id.bdmv', 'w') as ID:
            ID.write('id\n')

        if self._NoXML:
            return

        with open(MetaDir / 'bdmt_eng.xml', 'w') as XML:
            XML.write(xmltodict.unparse(self._Dict, pretty=True))

    def make(self, Root: Path):
        self._Root = Root
        self._Dir = self.getRoot() / 'FAKE_BD'
        self.makeTree(self._Dir)

    def rm(self):
        shutil.rmtree(self._Dir)

    def mountLoop(self, File: Path):
        raise RuntimeError('Should not loop mount over BD tree')

    def getRoot(self):
        return self._Root


class MockMakeMKVTree(MockBDTree):
    def __init__(self, NoXML=False, SepChar='-', Suffix='Season 1'):
        super().__init__(NoXML, SepChar, Suffix)

    def make(self, Root: Path):
        self._Root = Root
        self.makeTree(self.getRoot())

        MakeMKVDir = self.getRoot() / 'MAKEMKV'
        MakeMKVDir.mkdir(parents=True, exist_ok=True)
        with open(MakeMKVDir / 'mkv', 'w') as MKV:
            MKV.write('mkv\n')

        # MakeMKV strips encryption.
        AACSDir = self.getRoot() / 'AACS'
        shutil.rmtree(AACSDir)


class MockUDFTree(MockFSTree):
    def __init__(self):
        super().__init__()
        self._LoopFile = None

    def make(self, Root: Path):
        self._Dir = Root
        Root.mkdir(parents=True, exist_ok=True)

    def rm(self):
        import shutil
        assert self._LoopFile
        # Note each file created in the loop mount by writing its path the the
        # looped file.
        with open(self._LoopFile, 'w') as Output:
            for Root, Dirs, Files in self._Dir.walk():
                for File in Files:
                    FilePath = Root / File
                    if FilePath.is_relative_to(
                            self.getRoot() / 'FAKE_BD'
                    ):
                        # Encrypted BD image
                        FileName = str(
                            (Root / File).relative_to(
                                self.getRoot() / 'FAKE_BD'
                            )
                        )
                    else:
                        # MakeMKV image
                        FileName = str(
                            (Root / File).relative_to(
                                self.getRoot()
                            )
                        )

                    Output.write(FileName + '\n')

        shutil.rmtree(self._Dir)

    def mountLoop(self, File: Path):
        self._LoopFile = File

    def getRoot(self):
        return self._Dir


type MockCDParanoiaSubprocessConstructorArg = Sequence[MockDiscIDTrack]
type MockDDSubprocessConstructorArg = MockBDTree
type MockMakeMKVConSubprocessConstructorArg = Tuple[MockBDTree, list[VideoTrack]]
type MockFlacSubprocessConstructorArg = Any
type MockMetaFlacSubprocessConstructorArg = Sequence[Dict[str, str]]
type MockXorrisofsSubprocessConstructorArg = MockBDTree

class MockCommand:
    def __init__(self, Cmd: str, Output: str):
        self._Cmd = Cmd
        self._Output = Output

    def __call__(self, *Args) -> str:
        return self._Output


class MockSubprocess:
    def __init__(self):
        self.argnum = 0

    def cycle(self):
        self.argnum += 1

    def reset(self):
        self.argnum = 0

    @abstractmethod
    def run(self, Args: Sequence[str]):
        pass

    def popen(self, Args: Sequence[str], stdout, stderr):
        assert stdout == subprocess.PIPE
        assert stderr == subprocess.PIPE
        self.Output = self.run(Args)
        return self

    def communicate(self):
        return (self.Output.encode(), ''.encode())

    def poll(self):
        return 0

class MockEchoSubprocess(MockSubprocess):
    def run(self, Args: Sequence[str]):
        return ' '.join(Args[1:])


class MockPassSubprocess(MockSubprocess):
    def run(self, Args: Sequence[str]):
        assert len(Args) == 2
        assert Args[0] == 'pass'
        assert Args[1] == 'musicbrainz.org/password'
        return 'pass'


class MockBlockdevSubprocess(MockSubprocess):
    def __init__(self):
        super().__init__()
        self.BlockSize = 2048
        self.NumBlocks = 20000

    def run(self, Args: Sequence[str]):
        for Arg in Args:
            if Arg == '--getsz':
                return str((self.BlockSize * self.NumBlocks) // 512)
            elif Arg == '--getbsz':
                return str(self.BlockSize)

        return ''


class MockCDParanoiaSubprocess(MockSubprocess):
    def __init__(self, CDTracks: Sequence[MockDiscIDTrack]):
        super().__init__()
        self._Tracks = CDTracks

    def run(self, Args: Sequence[str]):
        ext = 'wav'
        if '-f' in Args:
            ext = 'aiff'

        Tracks = list()
        if '--batch' in Args:
            Tracks = [str(Track.number) for Track in self._Tracks]

        PosArgs = filter(lambda arg: not arg.startswith('-'), Args)
        Command = next(PosArgs)
        try:
            TrackNum = next(PosArgs)
        except StopIteration:
            TrackNum = None

        try:
            OutFileName = next(PosArgs)
        except StopIteration:
            OutFileName = f'cdda.{ext}'

        if TrackNum == '1-':
            # Ripping disc-at-once.
            File = Path(OutFileName)
            File.touch()
            return

        if TrackNum:
            assert TrackNum.isdigit()
            # Should not use --batch with a track number.
            assert not Tracks
            Tracks.append(TrackNum)
        else:
            # Should have used --batch.
            assert Tracks

        for Track in self._Tracks:
            if str(Track.number) in Tracks:
                File = Path.cwd() / f'track{Track.number:02}.cdda.{ext}'
                print(f'Ripping to {File}')
                File.touch()


class MockDDSubprocess(MockSubprocess):
    def __init__(self, BD: MockBDTree):
        super().__init__()
        self._BD = BD

    def run(self, Args: Sequence[str]):
        ext = 'udf'

        Input = None
        Output = None

        for Arg in Args:
            if Arg.startswith('if='):
                Input = Arg.split('=')[1].strip()
            elif Arg.startswith('of='):
                Output = Arg.split('=')[1].strip()

        assert Input
        assert Output

        Path(Output).touch()


class MockMakeMKVConSubprocess(MockSubprocess):
    def __init__(
            self, BDTreeAndTracks: tuple[MockBDTree, list[VideoTrack]]
    ):
        super().__init__()
        self._BDTree = BDTreeAndTracks[0]
        self._Tracks = BDTreeAndTracks[1]

    def run(self, Args: Sequence[str]):
        Mode = None
        Output = None
        Type = None
        Device = None
        Decrypt =  False
        Robot = False
        Messages = None
        Progress = None

        assert Args[0] == '/usr/bin/makemkvcon'

        for Arg in Args[1:]:
            if Arg == 'backup' or Arg == 'info' or Arg == 'mkv':
                Mode = Arg
            elif Arg.startswith('disc:'):
                Type, Device = Arg.split(':')
            elif Arg.startswith('dev:'):
                Type, Device = Arg.split(':')
            elif Arg == '--decrypt':
                Decrypt = True
            elif Arg == '--robot':
                Robot = True
            elif Arg == '--messages=-stdout':
                Messages = 'stdout'
            elif Arg == '--progress=-stdout':
                Progress = 'stdout'
            elif Arg == '--progress=-same':
                assert Messages
                Progress = Messages
            elif Arg == 'mkv' or Arg == 'f' or Arg == 'reg':
                raise RuntimeError(f'makemkvcon command {Arg} not tested')
            elif Arg.startswith('-'):
                raise RuntimeError(f'makemkvcon option {Arg} not tested')
            else:
                Output = Path(Arg)

        assert Device

        print(f'Running makemkvcon {Args}')

        match Mode:
            case 'backup':
                assert Type == 'disc'
                assert Output
                assert Decrypt, 'Encrypted backup not tested'
                Tree = MockMakeMKVTree()
                Tree.make(Output)
                Usage = 0
                BlockSize = BDBLKSIZE
                for Root, Dirs, Files in Output.walk():
                    for File in Files:
                        Usage += (Root / File).stat().st_blocks * BlockSize
                print(f'Created fake MakeMKV tree {Output} Usage: {Usage}')
                return ''
            case 'mkv':
                assert Type == 'disc'
                assert Output
                Path(Output).mkdir(parents=True)
                for Track in self._Tracks:
                    OutFile = Path(Output) / Track.RippedPath.name
                    print(f'touch {OutFile}')
                    OutFile.touch()
                    assert OutFile.exists()
                    assert OutFile.is_file()
            case 'info':
                assert Robot
                assert Messages == 'stdout'

                DiscName, _ = self._Tracks[0].Title.split('_')
                InfoOutput = f"""MSG:1005,0,1,"MakeMKV v1.18.1 linux(x64-release) started","%1 started","MakeMKV v1.18.1 linux(x64-release)"
DRV:0,0,999,0,"BD-RE HL-DT-ST BD-RE  WH16NS60 1.02 KL9N52A3942","","/dev/sr0"
DRV:1,256,999,0,"","",""
DRV:2,256,999,0,"","",""
DRV:3,256,999,0,"","",""
DRV:4,256,999,0,"","",""
DRV:5,256,999,0,"","",""
DRV:6,256,999,0,"","",""
DRV:7,256,999,0,"","",""
DRV:8,256,999,0,"","",""
DRV:9,256,999,0,"","",""
DRV:10,256,999,0,"","",""
DRV:11,256,999,0,"","",""
DRV:12,256,999,0,"","",""
DRV:13,256,999,0,"","",""
DRV:14,256,999,0,"","",""
DRV:15,256,999,0,"","",""
DRV:0,2,999,12,"BD-RE HL-DT-ST BD-RE  WH16NS60 1.02 KL9N52A3942","BABYLON5_S1D2","/dev/sr0"
MSG:1011,0,1,"Using LibreDrive mode (v06.3 id=7FA2657C7667)","%1","Using LibreDrive mode (v06.3 id=7FA2657C7667)"
MSG:3007,0,0,"Using direct disc access mode","Using direct disc access mode"
MSG:5085,0,0,"Loaded content hash table, will verify integrity of M2TS files.","Loaded content hash table, will verify integrity of M2TS files."
MSG:3307,0,2,"File 00007.mpls was added as title #0","File %1 was added as title #%2","00007.mpls","0"
MSG:3307,0,2,"File 00003.mpls was added as title #1","File %1 was added as title #%2","00003.mpls","1"
MSG:3307,0,2,"File 00002.mpls was added as title #2","File %1 was added as title #%2","00002.mpls","2"
MSG:3307,0,2,"File 00001.mpls was added as title #3","File %1 was added as title #%2","00001.mpls","3"
MSG:3307,0,2,"File 00008.mpls was added as title #4","File %1 was added as title #%2","00008.mpls","4"
MSG:3307,16777216,2,"File 00004.mpls was added as title #5","File %1 was added as title #%2","00004.mpls","5"
MSG:3025,16777216,3,"Title #00006.mpls has length of 340 seconds which is less than minimum title length of 600 seconds and was therefore skipped","Title #%1 has length of %2 seconds which is less than minimum title length of %3 seconds and was therefore skipped","00006.mpls","340","600"
MSG:3025,16777216,3,"Title #00001.m2ts has length of 1 seconds which is less than minimum title length of 600 seconds and was therefore skipped","Title #%1 has length of %2 seconds which is less than minimum title length of %3 seconds and was therefore skipped","00001.m2ts","1","600"
MSG:3025,16777216,3,"Title #00501.m2ts has length of 23 seconds which is less than minimum title length of 600 seconds and was therefore skipped","Title #%1 has length of %2 seconds which is less than minimum title length of %3 seconds and was therefore skipped","00501.m2ts","23","600"
MSG:3025,16777216,3,"Title #00000.m2ts has length of 13 seconds which is less than minimum title length of 600 seconds and was therefore skipped","Title #%1 has length of %2 seconds which is less than minimum title length of %3 seconds and was therefore skipped","00000.m2ts","13","600"
MSG:3025,0,3,"Title #00502.m2ts has length of 340 seconds which is less than minimum title length of 600 seconds and was therefore skipped","Title #%1 has length of %2 seconds which is less than minimum title length of %3 seconds and was therefore skipped","00502.m2ts","340","600"
MSG:5011,0,0,"Operation successfully completed","Operation successfully completed"
TCOUNT:6
CINFO:1,6209,"Blu-ray disc"
CINFO:2,0,"{DiscName}"
CINFO:28,0,"eng"
CINFO:29,0,"English"
CINFO:30,0,"{DiscName}"
CINFO:31,6119,"<b>Source information</b><br>"
CINFO:32,0,"BABYLON5_S1D2"
CINFO:33,0,"0"
TINFO:0,2,0,"{DiscName}"
TINFO:0,8,0,"8"
TINFO:0,9,0,"0:44:12"
TINFO:0,10,0,"7.4 GB"
TINFO:0,11,0,"7950747648"
TINFO:0,16,0,"00007.mpls"
TINFO:0,25,0,"1"
TINFO:0,26,0,"105"
TINFO:0,27,0,"{DiscName}_t00.mkv"
TINFO:0,28,0,"eng"
TINFO:0,29,0,"English"
TINFO:0,30,0,"{DiscName} - 8 chapter(s) , 7.4 GB"
TINFO:0,31,6120,"<b>Title information</b><br>"
TINFO:0,33,0,"0"
SINFO:0,0,1,6201,"Video"
SINFO:0,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:0,0,6,0,"Mpeg4"
SINFO:0,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:0,0,19,0,"1920x1080"
SINFO:0,0,20,0,"16:9"
SINFO:0,0,21,0,"23.976 (24000/1001)"
SINFO:0,0,22,0,"0"
SINFO:0,0,28,0,"eng"
SINFO:0,0,29,0,"English"
SINFO:0,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:0,0,31,6121,"<b>Track information</b><br>"
SINFO:0,0,33,0,"0"
SINFO:0,0,38,0,""
SINFO:0,0,42,5088,"( Lossless conversion )"
SINFO:0,1,1,6202,"Audio"
SINFO:0,1,2,0,"Surround 5.1"
SINFO:0,1,3,0,"eng"
SINFO:0,1,4,0,"English"
SINFO:0,1,5,0,"A_DTS"
SINFO:0,1,6,0,"DTS-HD MA"
SINFO:0,1,7,0,"DTS-HD Master Audio"
SINFO:0,1,14,0,"6"
SINFO:0,1,17,0,"48000"
SINFO:0,1,18,0,"16"
SINFO:0,1,22,0,"1024"
SINFO:0,1,28,0,"eng"
SINFO:0,1,29,0,"English"
SINFO:0,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:0,1,31,6121,"<b>Track information</b><br>"
SINFO:0,1,33,0,"90"
SINFO:0,1,38,0,"d"
SINFO:0,1,39,0,"Default"
SINFO:0,1,40,0,"5.1(side)"
SINFO:0,1,42,5088,"( Lossless conversion )"
SINFO:0,2,1,6202,"Audio"
SINFO:0,2,2,0,"Surround 5.1"
SINFO:0,2,3,0,"eng"
SINFO:0,2,4,0,"English"
SINFO:0,2,5,0,"A_DTS"
SINFO:0,2,6,0,"DTS"
SINFO:0,2,7,0,"DTS"
SINFO:0,2,13,0,"1.5 Mb/s"
SINFO:0,2,14,0,"6"
SINFO:0,2,17,0,"48000"
SINFO:0,2,22,0,"2304"
SINFO:0,2,28,0,"eng"
SINFO:0,2,29,0,"English"
SINFO:0,2,30,0,"DTS Surround 5.1 English"
SINFO:0,2,31,6121,"<b>Track information</b><br>"
SINFO:0,2,33,0,"90"
SINFO:0,2,38,0,""
SINFO:0,2,40,0,"5.1(side)"
SINFO:0,2,42,5088,"( Lossless conversion )"
SINFO:0,3,1,6203,"Subtitles"
SINFO:0,3,3,0,"eng"
SINFO:0,3,4,0,"English"
SINFO:0,3,5,0,"S_HDMV/PGS"
SINFO:0,3,6,0,"PGS"
SINFO:0,3,7,0,"HDMV PGS Subtitles"
SINFO:0,3,22,0,"0"
SINFO:0,3,28,0,"eng"
SINFO:0,3,29,0,"English"
SINFO:0,3,30,0,"PGS English"
SINFO:0,3,31,6121,"<b>Track information</b><br>"
SINFO:0,3,33,0,"90"
SINFO:0,3,38,0,""
SINFO:0,3,42,5088,"( Lossless conversion )"
SINFO:0,4,1,6203,"Subtitles"
SINFO:0,4,3,0,"eng"
SINFO:0,4,4,0,"English"
SINFO:0,4,5,0,"S_HDMV/PGS"
SINFO:0,4,6,0,"PGS"
SINFO:0,4,7,0,"HDMV PGS Subtitles"
SINFO:0,4,22,0,"6144"
SINFO:0,4,28,0,"eng"
SINFO:0,4,29,0,"English"
SINFO:0,4,30,0,"PGS English  (forced only)"
SINFO:0,4,31,6121,"<b>Track information</b><br>"
SINFO:0,4,33,0,"90"
SINFO:0,4,38,0,"d"
SINFO:0,4,39,0,"Default"
SINFO:0,4,42,5088,"( Lossless conversion )"
TINFO:1,2,0,"{DiscName}"
TINFO:1,8,0,"8"
TINFO:1,9,0,"0:44:10"
TINFO:1,10,0,"7.3 GB"
TINFO:1,11,0,"7938729984"
TINFO:1,16,0,"00003.mpls"
TINFO:1,25,0,"1"
TINFO:1,26,0,"103"
TINFO:1,27,0,"{DiscName}_t01.mkv"
TINFO:1,28,0,"eng"
TINFO:1,29,0,"English"
TINFO:1,30,0,"{DiscName} - 8 chapter(s) , 7.3 GB"
TINFO:1,31,6120,"<b>Title information</b><br>"
TINFO:1,33,0,"0"
SINFO:1,0,1,6201,"Video"
SINFO:1,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:1,0,6,0,"Mpeg4"
SINFO:1,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:1,0,19,0,"1920x1080"
SINFO:1,0,20,0,"16:9"
SINFO:1,0,21,0,"23.976 (24000/1001)"
SINFO:1,0,22,0,"0"
SINFO:1,0,28,0,"eng"
SINFO:1,0,29,0,"English"
SINFO:1,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:1,0,31,6121,"<b>Track information</b><br>"
SINFO:1,0,33,0,"0"
SINFO:1,0,38,0,""
SINFO:1,0,42,5088,"( Lossless conversion )"
SINFO:1,1,1,6202,"Audio"
SINFO:1,1,2,0,"Surround 5.1"
SINFO:1,1,3,0,"eng"
SINFO:1,1,4,0,"English"
SINFO:1,1,5,0,"A_DTS"
SINFO:1,1,6,0,"DTS-HD MA"
SINFO:1,1,7,0,"DTS-HD Master Audio"
SINFO:1,1,14,0,"6"
SINFO:1,1,17,0,"48000"
SINFO:1,1,18,0,"16"
SINFO:1,1,22,0,"1024"
SINFO:1,1,28,0,"eng"
SINFO:1,1,29,0,"English"
SINFO:1,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:1,1,31,6121,"<b>Track information</b><br>"
SINFO:1,1,33,0,"90"
SINFO:1,1,38,0,"d"
SINFO:1,1,39,0,"Default"
SINFO:1,1,40,0,"5.1(side)"
SINFO:1,1,42,5088,"( Lossless conversion )"
SINFO:1,2,1,6202,"Audio"
SINFO:1,2,2,0,"Surround 5.1"
SINFO:1,2,3,0,"eng"
SINFO:1,2,4,0,"English"
SINFO:1,2,5,0,"A_DTS"
SINFO:1,2,6,0,"DTS"
SINFO:1,2,7,0,"DTS"
SINFO:1,2,13,0,"1.5 Mb/s"
SINFO:1,2,14,0,"6"
SINFO:1,2,17,0,"48000"
SINFO:1,2,22,0,"2304"
SINFO:1,2,28,0,"eng"
SINFO:1,2,29,0,"English"
SINFO:1,2,30,0,"DTS Surround 5.1 English"
SINFO:1,2,31,6121,"<b>Track information</b><br>"
SINFO:1,2,33,0,"90"
SINFO:1,2,38,0,""
SINFO:1,2,40,0,"5.1(side)"
SINFO:1,2,42,5088,"( Lossless conversion )"
SINFO:1,3,1,6203,"Subtitles"
SINFO:1,3,3,0,"eng"
SINFO:1,3,4,0,"English"
SINFO:1,3,5,0,"S_HDMV/PGS"
SINFO:1,3,6,0,"PGS"
SINFO:1,3,7,0,"HDMV PGS Subtitles"
SINFO:1,3,22,0,"0"
SINFO:1,3,28,0,"eng"
SINFO:1,3,29,0,"English"
SINFO:1,3,30,0,"PGS English"
SINFO:1,3,31,6121,"<b>Track information</b><br>"
SINFO:1,3,33,0,"90"
SINFO:1,3,38,0,""
SINFO:1,3,42,5088,"( Lossless conversion )"
SINFO:1,4,1,6203,"Subtitles"
SINFO:1,4,3,0,"eng"
SINFO:1,4,4,0,"English"
SINFO:1,4,5,0,"S_HDMV/PGS"
SINFO:1,4,6,0,"PGS"
SINFO:1,4,7,0,"HDMV PGS Subtitles"
SINFO:1,4,22,0,"6144"
SINFO:1,4,28,0,"eng"
SINFO:1,4,29,0,"English"
SINFO:1,4,30,0,"PGS English  (forced only)"
SINFO:1,4,31,6121,"<b>Track information</b><br>"
SINFO:1,4,33,0,"90"
SINFO:1,4,38,0,"d"
SINFO:1,4,39,0,"Default"
SINFO:1,4,42,5088,"( Lossless conversion )"
TINFO:2,2,0,"{DiscName}"
TINFO:2,8,0,"8"
TINFO:2,9,0,"0:44:05"
TINFO:2,10,0,"7.3 GB"
TINFO:2,11,0,"7916378112"
TINFO:2,16,0,"00002.mpls"
TINFO:2,25,0,"1"
TINFO:2,26,0,"102"
TINFO:2,27,0,"{DiscName}_t02.mkv"
TINFO:2,28,0,"eng"
TINFO:2,29,0,"English"
TINFO:2,30,0,"{DiscName} - 8 chapter(s) , 7.3 GB"
TINFO:2,31,6120,"<b>Title information</b><br>"
TINFO:2,33,0,"0"
SINFO:2,0,1,6201,"Video"
SINFO:2,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:2,0,6,0,"Mpeg4"
SINFO:2,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:2,0,19,0,"1920x1080"
SINFO:2,0,20,0,"16:9"
SINFO:2,0,21,0,"23.976 (24000/1001)"
SINFO:2,0,22,0,"0"
SINFO:2,0,28,0,"eng"
SINFO:2,0,29,0,"English"
SINFO:2,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:2,0,31,6121,"<b>Track information</b><br>"
SINFO:2,0,33,0,"0"
SINFO:2,0,38,0,""
SINFO:2,0,42,5088,"( Lossless conversion )"
SINFO:2,1,1,6202,"Audio"
SINFO:2,1,2,0,"Surround 5.1"
SINFO:2,1,3,0,"eng"
SINFO:2,1,4,0,"English"
SINFO:2,1,5,0,"A_DTS"
SINFO:2,1,6,0,"DTS-HD MA"
SINFO:2,1,7,0,"DTS-HD Master Audio"
SINFO:2,1,14,0,"6"
SINFO:2,1,17,0,"48000"
SINFO:2,1,18,0,"16"
SINFO:2,1,22,0,"1024"
SINFO:2,1,28,0,"eng"
SINFO:2,1,29,0,"English"
SINFO:2,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:2,1,31,6121,"<b>Track information</b><br>"
SINFO:2,1,33,0,"90"
SINFO:2,1,38,0,"d"
SINFO:2,1,39,0,"Default"
SINFO:2,1,40,0,"5.1(side)"
SINFO:2,1,42,5088,"( Lossless conversion )"
SINFO:2,2,1,6202,"Audio"
SINFO:2,2,2,0,"Surround 5.1"
SINFO:2,2,3,0,"eng"
SINFO:2,2,4,0,"English"
SINFO:2,2,5,0,"A_DTS"
SINFO:2,2,6,0,"DTS"
SINFO:2,2,7,0,"DTS"
SINFO:2,2,13,0,"1.5 Mb/s"
SINFO:2,2,14,0,"6"
SINFO:2,2,17,0,"48000"
SINFO:2,2,22,0,"2304"
SINFO:2,2,28,0,"eng"
SINFO:2,2,29,0,"English"
SINFO:2,2,30,0,"DTS Surround 5.1 English"
SINFO:2,2,31,6121,"<b>Track information</b><br>"
SINFO:2,2,33,0,"90"
SINFO:2,2,38,0,""
SINFO:2,2,40,0,"5.1(side)"
SINFO:2,2,42,5088,"( Lossless conversion )"
SINFO:2,3,1,6203,"Subtitles"
SINFO:2,3,3,0,"eng"
SINFO:2,3,4,0,"English"
SINFO:2,3,5,0,"S_HDMV/PGS"
SINFO:2,3,6,0,"PGS"
SINFO:2,3,7,0,"HDMV PGS Subtitles"
SINFO:2,3,22,0,"0"
SINFO:2,3,28,0,"eng"
SINFO:2,3,29,0,"English"
SINFO:2,3,30,0,"PGS English"
SINFO:2,3,31,6121,"<b>Track information</b><br>"
SINFO:2,3,33,0,"90"
SINFO:2,3,38,0,""
SINFO:2,3,42,5088,"( Lossless conversion )"
SINFO:2,4,1,6203,"Subtitles"
SINFO:2,4,3,0,"eng"
SINFO:2,4,4,0,"English"
SINFO:2,4,5,0,"S_HDMV/PGS"
SINFO:2,4,6,0,"PGS"
SINFO:2,4,7,0,"HDMV PGS Subtitles"
SINFO:2,4,22,0,"6144"
SINFO:2,4,28,0,"eng"
SINFO:2,4,29,0,"English"
SINFO:2,4,30,0,"PGS English  (forced only)"
SINFO:2,4,31,6121,"<b>Track information</b><br>"
SINFO:2,4,33,0,"90"
SINFO:2,4,38,0,"d"
SINFO:2,4,39,0,"Default"
SINFO:2,4,42,5088,"( Lossless conversion )"
TINFO:3,2,0,"{DiscName}"
TINFO:3,8,0,"8"
TINFO:3,9,0,"0:44:03"
TINFO:3,10,0,"7.3 GB"
TINFO:3,11,0,"7922995200"
TINFO:3,16,0,"00001.mpls"
TINFO:3,25,0,"1"
TINFO:3,26,0,"101"
TINFO:3,27,0,"{DiscName}_t03.mkv"
TINFO:3,28,0,"eng"
TINFO:3,29,0,"English"
TINFO:3,30,0,"{DiscName} - 8 chapter(s) , 7.3 GB"
TINFO:3,31,6120,"<b>Title information</b><br>"
TINFO:3,33,0,"0"
SINFO:3,0,1,6201,"Video"
SINFO:3,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:3,0,6,0,"Mpeg4"
SINFO:3,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:3,0,19,0,"1920x1080"
SINFO:3,0,20,0,"16:9"
SINFO:3,0,21,0,"23.976 (24000/1001)"
SINFO:3,0,22,0,"0"
SINFO:3,0,28,0,"eng"
SINFO:3,0,29,0,"English"
SINFO:3,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:3,0,31,6121,"<b>Track information</b><br>"
SINFO:3,0,33,0,"0"
SINFO:3,0,38,0,""
SINFO:3,0,42,5088,"( Lossless conversion )"
SINFO:3,1,1,6202,"Audio"
SINFO:3,1,2,0,"Surround 5.1"
SINFO:3,1,3,0,"eng"
SINFO:3,1,4,0,"English"
SINFO:3,1,5,0,"A_DTS"
SINFO:3,1,6,0,"DTS-HD MA"
SINFO:3,1,7,0,"DTS-HD Master Audio"
SINFO:3,1,14,0,"6"
SINFO:3,1,17,0,"48000"
SINFO:3,1,18,0,"16"
SINFO:3,1,22,0,"1024"
SINFO:3,1,28,0,"eng"
SINFO:3,1,29,0,"English"
SINFO:3,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:3,1,31,6121,"<b>Track information</b><br>"
SINFO:3,1,33,0,"90"
SINFO:3,1,38,0,"d"
SINFO:3,1,39,0,"Default"
SINFO:3,1,40,0,"5.1(side)"
SINFO:3,1,42,5088,"( Lossless conversion )"
SINFO:3,2,1,6202,"Audio"
SINFO:3,2,2,0,"Surround 5.1"
SINFO:3,2,3,0,"eng"
SINFO:3,2,4,0,"English"
SINFO:3,2,5,0,"A_DTS"
SINFO:3,2,6,0,"DTS"
SINFO:3,2,7,0,"DTS"
SINFO:3,2,13,0,"1.5 Mb/s"
SINFO:3,2,14,0,"6"
SINFO:3,2,17,0,"48000"
SINFO:3,2,22,0,"2304"
SINFO:3,2,28,0,"eng"
SINFO:3,2,29,0,"English"
SINFO:3,2,30,0,"DTS Surround 5.1 English"
SINFO:3,2,31,6121,"<b>Track information</b><br>"
SINFO:3,2,33,0,"90"
SINFO:3,2,38,0,""
SINFO:3,2,40,0,"5.1(side)"
SINFO:3,2,42,5088,"( Lossless conversion )"
SINFO:3,3,1,6203,"Subtitles"
SINFO:3,3,3,0,"eng"
SINFO:3,3,4,0,"English"
SINFO:3,3,5,0,"S_HDMV/PGS"
SINFO:3,3,6,0,"PGS"
SINFO:3,3,7,0,"HDMV PGS Subtitles"
SINFO:3,3,22,0,"0"
SINFO:3,3,28,0,"eng"
SINFO:3,3,29,0,"English"
SINFO:3,3,30,0,"PGS English"
SINFO:3,3,31,6121,"<b>Track information</b><br>"
SINFO:3,3,33,0,"90"
SINFO:3,3,38,0,""
SINFO:3,3,42,5088,"( Lossless conversion )"
SINFO:3,4,1,6203,"Subtitles"
SINFO:3,4,3,0,"eng"
SINFO:3,4,4,0,"English"
SINFO:3,4,5,0,"S_HDMV/PGS"
SINFO:3,4,6,0,"PGS"
SINFO:3,4,7,0,"HDMV PGS Subtitles"
SINFO:3,4,22,0,"6144"
SINFO:3,4,28,0,"eng"
SINFO:3,4,29,0,"English"
SINFO:3,4,30,0,"PGS English  (forced only)"
SINFO:3,4,31,6121,"<b>Track information</b><br>"
SINFO:3,4,33,0,"90"
SINFO:3,4,38,0,"d"
SINFO:3,4,39,0,"Default"
SINFO:3,4,42,5088,"( Lossless conversion )"
TINFO:4,2,0,"{DiscName}"
TINFO:4,8,0,"8"
TINFO:4,9,0,"0:44:03"
TINFO:4,10,0,"7.3 GB"
TINFO:4,11,0,"7906301952"
TINFO:4,16,0,"00008.mpls"
TINFO:4,25,0,"1"
TINFO:4,26,0,"106"
TINFO:4,27,0,"{DiscName}_t04.mkv"
TINFO:4,28,0,"eng"
TINFO:4,29,0,"English"
TINFO:4,30,0,"{DiscName} - 8 chapter(s) , 7.3 GB"
TINFO:4,31,6120,"<b>Title information</b><br>"
TINFO:4,33,0,"0"
SINFO:4,0,1,6201,"Video"
SINFO:4,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:4,0,6,0,"Mpeg4"
SINFO:4,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:4,0,19,0,"1920x1080"
SINFO:4,0,20,0,"16:9"
SINFO:4,0,21,0,"23.976 (24000/1001)"
SINFO:4,0,22,0,"0"
SINFO:4,0,28,0,"eng"
SINFO:4,0,29,0,"English"
SINFO:4,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:4,0,31,6121,"<b>Track information</b><br>"
SINFO:4,0,33,0,"0"
SINFO:4,0,38,0,""
SINFO:4,0,42,5088,"( Lossless conversion )"
SINFO:4,1,1,6202,"Audio"
SINFO:4,1,2,0,"Surround 5.1"
SINFO:4,1,3,0,"eng"
SINFO:4,1,4,0,"English"
SINFO:4,1,5,0,"A_DTS"
SINFO:4,1,6,0,"DTS-HD MA"
SINFO:4,1,7,0,"DTS-HD Master Audio"
SINFO:4,1,14,0,"6"
SINFO:4,1,17,0,"48000"
SINFO:4,1,18,0,"16"
SINFO:4,1,22,0,"1024"
SINFO:4,1,28,0,"eng"
SINFO:4,1,29,0,"English"
SINFO:4,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:4,1,31,6121,"<b>Track information</b><br>"
SINFO:4,1,33,0,"90"
SINFO:4,1,38,0,"d"
SINFO:4,1,39,0,"Default"
SINFO:4,1,40,0,"5.1(side)"
SINFO:4,1,42,5088,"( Lossless conversion )"
SINFO:4,2,1,6202,"Audio"
SINFO:4,2,2,0,"Surround 5.1"
SINFO:4,2,3,0,"eng"
SINFO:4,2,4,0,"English"
SINFO:4,2,5,0,"A_DTS"
SINFO:4,2,6,0,"DTS"
SINFO:4,2,7,0,"DTS"
SINFO:4,2,13,0,"1.5 Mb/s"
SINFO:4,2,14,0,"6"
SINFO:4,2,17,0,"48000"
SINFO:4,2,22,0,"2304"
SINFO:4,2,28,0,"eng"
SINFO:4,2,29,0,"English"
SINFO:4,2,30,0,"DTS Surround 5.1 English"
SINFO:4,2,31,6121,"<b>Track information</b><br>"
SINFO:4,2,33,0,"90"
SINFO:4,2,38,0,""
SINFO:4,2,40,0,"5.1(side)"
SINFO:4,2,42,5088,"( Lossless conversion )"
SINFO:4,3,1,6203,"Subtitles"
SINFO:4,3,3,0,"eng"
SINFO:4,3,4,0,"English"
SINFO:4,3,5,0,"S_HDMV/PGS"
SINFO:4,3,6,0,"PGS"
SINFO:4,3,7,0,"HDMV PGS Subtitles"
SINFO:4,3,22,0,"0"
SINFO:4,3,28,0,"eng"
SINFO:4,3,29,0,"English"
SINFO:4,3,30,0,"PGS English"
SINFO:4,3,31,6121,"<b>Track information</b><br>"
SINFO:4,3,33,0,"90"
SINFO:4,3,38,0,""
SINFO:4,3,42,5088,"( Lossless conversion )"
SINFO:4,4,1,6203,"Subtitles"
SINFO:4,4,3,0,"eng"
SINFO:4,4,4,0,"English"
SINFO:4,4,5,0,"S_HDMV/PGS"
SINFO:4,4,6,0,"PGS"
SINFO:4,4,7,0,"HDMV PGS Subtitles"
SINFO:4,4,22,0,"6144"
SINFO:4,4,28,0,"eng"
SINFO:4,4,29,0,"English"
SINFO:4,4,30,0,"PGS English  (forced only)"
SINFO:4,4,31,6121,"<b>Track information</b><br>"
SINFO:4,4,33,0,"90"
SINFO:4,4,38,0,"d"
SINFO:4,4,39,0,"Default"
SINFO:4,4,42,5088,"( Lossless conversion )"
TINFO:5,2,0,"{DiscName}"
TINFO:5,8,0,"8"
TINFO:5,9,0,"0:44:03"
TINFO:5,10,0,"7.3 GB"
TINFO:5,11,0,"7927099392"
TINFO:5,16,0,"00004.mpls"
TINFO:5,25,0,"1"
TINFO:5,26,0,"104"
TINFO:5,27,0,"{DiscName}_t05.mkv"
TINFO:5,28,0,"eng"
TINFO:5,29,0,"English"
TINFO:5,30,0,"{DiscName} - 8 chapter(s) , 7.3 GB"
TINFO:5,31,6120,"<b>Title information</b><br>"
TINFO:5,33,0,"0"
SINFO:5,0,1,6201,"Video"
SINFO:5,0,5,0,"V_MPEG4/ISO/AVC"
SINFO:5,0,6,0,"Mpeg4"
SINFO:5,0,7,0,"Mpeg4 AVC High@L4.1"
SINFO:5,0,19,0,"1920x1080"
SINFO:5,0,20,0,"16:9"
SINFO:5,0,21,0,"23.976 (24000/1001)"
SINFO:5,0,22,0,"0"
SINFO:5,0,28,0,"eng"
SINFO:5,0,29,0,"English"
SINFO:5,0,30,0,"Mpeg4 AVC High@L4.1"
SINFO:5,0,31,6121,"<b>Track information</b><br>"
SINFO:5,0,33,0,"0"
SINFO:5,0,38,0,""
SINFO:5,0,42,5088,"( Lossless conversion )"
SINFO:5,1,1,6202,"Audio"
SINFO:5,1,2,0,"Surround 5.1"
SINFO:5,1,3,0,"eng"
SINFO:5,1,4,0,"English"
SINFO:5,1,5,0,"A_DTS"
SINFO:5,1,6,0,"DTS-HD MA"
SINFO:5,1,7,0,"DTS-HD Master Audio"
SINFO:5,1,14,0,"6"
SINFO:5,1,17,0,"48000"
SINFO:5,1,18,0,"16"
SINFO:5,1,22,0,"1024"
SINFO:5,1,28,0,"eng"
SINFO:5,1,29,0,"English"
SINFO:5,1,30,0,"DTS-HD MA Surround 5.1 English"
SINFO:5,1,31,6121,"<b>Track information</b><br>"
SINFO:5,1,33,0,"90"
SINFO:5,1,38,0,"d"
SINFO:5,1,39,0,"Default"
SINFO:5,1,40,0,"5.1(side)"
SINFO:5,1,42,5088,"( Lossless conversion )"
SINFO:5,2,1,6202,"Audio"
SINFO:5,2,2,0,"Surround 5.1"
SINFO:5,2,3,0,"eng"
SINFO:5,2,4,0,"English"
SINFO:5,2,5,0,"A_DTS"
SINFO:5,2,6,0,"DTS"
SINFO:5,2,7,0,"DTS"
SINFO:5,2,13,0,"1.5 Mb/s"
SINFO:5,2,14,0,"6"
SINFO:5,2,17,0,"48000"
SINFO:5,2,22,0,"2304"
SINFO:5,2,28,0,"eng"
SINFO:5,2,29,0,"English"
SINFO:5,2,30,0,"DTS Surround 5.1 English"
SINFO:5,2,31,6121,"<b>Track information</b><br>"
SINFO:5,2,33,0,"90"
SINFO:5,2,38,0,""
SINFO:5,2,40,0,"5.1(side)"
SINFO:5,2,42,5088,"( Lossless conversion )"
SINFO:5,3,1,6203,"Subtitles"
SINFO:5,3,3,0,"eng"
SINFO:5,3,4,0,"English"
SINFO:5,3,5,0,"S_HDMV/PGS"
SINFO:5,3,6,0,"PGS"
SINFO:5,3,7,0,"HDMV PGS Subtitles"
SINFO:5,3,22,0,"0"
SINFO:5,3,28,0,"eng"
SINFO:5,3,29,0,"English"
SINFO:5,3,30,0,"PGS English"
SINFO:5,3,31,6121,"<b>Track information</b><br>"
SINFO:5,3,33,0,"90"
SINFO:5,3,38,0,""
SINFO:5,3,42,5088,"( Lossless conversion )"
SINFO:5,4,1,6203,"Subtitles"
SINFO:5,4,3,0,"eng"
SINFO:5,4,4,0,"English"
SINFO:5,4,5,0,"S_HDMV/PGS"
SINFO:5,4,6,0,"PGS"
SINFO:5,4,7,0,"HDMV PGS Subtitles"
SINFO:5,4,22,0,"6144"
SINFO:5,4,28,0,"eng"
SINFO:5,4,29,0,"English"
SINFO:5,4,30,0,"PGS English  (forced only)"
SINFO:5,4,31,6121,"<b>Track information</b><br>"
SINFO:5,4,33,0,"90"
SINFO:5,4,38,0,"d"
SINFO:5,4,39,0,"Default"
SINFO:5,4,42,5088,"( Lossless conversion )"
"""
                return InfoOutput
            case _:
                raise RuntimeError(f'Unimplemented makemkvcon mode {Mode}')


class MockXorrisofsSubprocess(MockSubprocess):
    def __init__(self, BD: MockBDTree):
        super().__init__()
        self._BD = BD

    def run(self, Args: Sequence[str]):
        Input = None
        Output = None
        ISOLevel = None

        assert Args[0] == '/usr/bin/xorrisofs'

        for Arg in Args[1:]:
            if Arg == '-o':
                Output = True
            elif Arg == '-iso-level':
                ISOLevel = True
            elif Arg.startswith('-'):
                raise RuntimeError(f'xorrisofs option {Arg} not recognized')
            else:
                if Output and not isinstance(Output, Path):
                    Output = Path(Arg)
                elif ISOLevel == True:
                    ISOLevel = int(Arg)
                else:
                    if Input:
                        raise RuntimeError(
                            f'xorrisofs option {Arg} not recognized, Input: '
                            f'{Input}, Output: {Output}'
                        )
                    Input = Path(Arg)

        assert ISOLevel
        assert ISOLevel == 4

        assert Input
        assert Input.exists()

        assert Output
        assert isinstance(Output, Path)
        assert Output.suffix == '.iso' or Output.suffix == '.isx'

        print(f'Running xorrisofs -iso-level {ISOLevel} {Input} -o {Output}')

        Output.parent.mkdir(parents=True, exist_ok=True)

        # Record files in the image.
        with TemporaryDirectory() as TempDir:
            with open(Output, 'w') as OutputFile:
                for Root, Dirs, Files in self._BD.getRoot().walk():
                    for File in Files:
                        FilePath = Root / File
                        if FilePath.is_relative_to(
                                self._BD.getRoot() / 'FAKE_BD'
                        ):
                            # Encrypted BD image
                            FileName = str(
                                (Root / File).relative_to(
                                    self._BD.getRoot() / 'FAKE_BD'
                                )
                            )
                        else:
                            # MakeMKV image
                            FileName = str(
                                (Root / File).relative_to(
                                    self._BD.getRoot()
                                )
                            )

                        OutputFile.write(FileName + '\n')
        assert Output.exists()
        assert Output.is_file()


class MockMkudffsSubprocess(MockSubprocess):
    def __init__(self):
        super().__init__()

    def run(self, Args: Sequence[str]):
        assert Args[0] == '/usr/bin/mkudffs'

        Output = None
        MakeBD = False
        Rev = None
        BlockSize = None
        Mode = None
        for Arg in Args[1:]:
            if Arg == '--media-type=bdr':
                MakeBD = True
            elif Arg == '--udfrev=2.01':
                Rev = '2.01'
            elif Arg == '--blocksize=512':
                BlockSize = '512'
            elif Arg == '--mode=0777':
                Mode = '0777'
            elif Arg.startswith('-'):
                raise RuntimeError(f'mkudffs option {Arg} not recognized')
            else:
                if not Output:
                    Output = Path(Arg)
                else:
                    raise RuntimeError(
                        f'mkudffs option {Arg} not recognized, Output: {Output}'
                    )

        assert Rev
        assert BlockSize
        assert Mode
        assert Output
        assert isinstance(Output, Path)
        assert Output.suffix == '.udf'
        assert Output.exists()
        assert Output.is_file()

        print(f'Running {Args}')


class MockFlacSubprocess(MockSubprocess):
    def __init__(self):
        super().__init__()

    def run(self, Args: Sequence[str]):
        assert Args[1] == '--best'
        InputFile = Path(Args[2])
        assert Args[3] == '-o'
        OutputFile = Path(Args[4])
        print(f'Transcoding {InputFile} -> {OutputFile}')
        assert InputFile.suffix == '.wav' or InputFile.suffix == '.aiff'
        InputFile.parent.mkdir(parents=True, exist_ok=True)
        OutputFile.parent.mkdir(parents=True, exist_ok=True)
        InputFile.touch()
        OutputFile.touch()


class MockMetaFlacSubprocess(MockSubprocess):
    def __init__(self, Tags: Sequence[Dict[str, str]]):
        super().__init__()
        self.Tags = Tags

    def run(self, Args: Sequence[str]):
        Tags = self.Tags[self.argnum]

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
                import shutil
                shutil.copyfile(InputTagFile, TagPath)
            else:
                print(f'Touching {TagPath}')
                TagPath.touch()


class MockMusicBrainz:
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
        return functools.reduce(
            lambda x, y: x + y,
            [Track.Length for Track in Release1Tracks().Tracks]
        )

    @classmethod
    def releaseOffsets(
            cls
    ):
        return [
            Offset for Offset in itertools.accumulate(
                [Track.Length for Track in Release1Tracks().Tracks]
            )
        ]

    @classmethod
    def releaseArtists(
            cls
    ):
        return ['A. Great Artist / AGA', 'Her Band / HB']

    @classmethod
    def _genTracks(
            cls,
            Tracks: MockTracks
    ):
        return [
            {
                'number': Track.Number,
                'length': Track.Length,
                'recording': {
                    'id': f't{Track.Number}',
                    'length': Track.Length,
                    'title': Track.Title,
                    'artist-credit-phrase': 'AGA & Her Band / AGAHB',
                },
            } for Track in Tracks.Tracks
        ]

    @classmethod
    def releaseTracks(
            cls
    ):
        return cls._genTracks(Release1Tracks())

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
        return functools.reduce(
            [Track.Length for Track in Release2Tracks().Tracks]
        )

    @classmethod
    def releaseOffsets2(
            cls
    ):
        return itertools.accumulate(
            [Track.Length for Track in Release2Tracks().Tracks]
        )

    @classmethod
    def releaseTracks2(
            cls
    ):
        return cls._genTracks(Release1Tracks())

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
                'offset-count': len(self.releaseOffsets()),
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


class MockDevice:
    class Attributes:
        def __init__(self, Device):
            self._Device = Device

        def asint(self, Attr: str):
            if Attr == 'size':
                BlockSize = BDBLKSIZE
                if self._Device._SysName.startswith('loop'):
                    with TemporaryDirectory() as TempDir:
                        Dir = Path(TempDir) / 'mockbdtree'
                        Tree = MockBDTree()
                        Tree.make(Dir)

                        Usage = 0
                        # We're accessing the BDTree
                        for Root, Dirs, Files in Dir.walk():
                            for File in Files:
                                Usage += (Root / File).stat().st_blocks * BlockSize
                        # Add 1% for metadata (this is how mkudffs.py creates
                        # the image).
                        return int(Usage * 1.01)

                # 2 GiB
                return BDSIZE // BlockSize

            raise RuntimeError(f'Unknown attribute {Attr}')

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

    @property
    def attributes(
            self
    ) -> Attributes:
        return self.Attributes(self)


class MockDevices:
    def __init__(
            self,
            Names: Sequence[str],
            Nodes: Sequence[str],
            Types: Sequence[str],
    ):
        self.Names = Names
        self.Nodes = Nodes
        self.Types = Types

    def devices(self):
        return [
            MockDevice(Name, Node, Type)
            for Name, Node, Type in zip(self.Names, self.Nodes, self.Types)
        ]

    def match(self, **kwargs):
        return self.devices()

    def __iter__(self):
        for Dev in self.devices():
            yield Dev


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


class MockPyUdevContext:
    def __init__(self, Devices: MockDevices):
        self._Devices = Devices
        pass

    def list_devices(self, subsystem, DEVTYPE):
        return self._Devices


class MockPyUdevMonitor:
    def __init__(self):
        pass


class MockPyUdevObserver:
    def __init__(self):
        pass


def removeDirectoryTree(path):
    """
    Recursively removes a directory tree, its subdirectories, and files.
    """
    if not os.path.exists(path):
        return

    if os.path.isfile(path):
        os.remove(path)
        return

    # If it's a directory, iterate through its contents
    for item in os.listdir(path):
        item_path = os.path.join(path, item)
        if os.path.isfile(item_path):
            os.remove(item_path)
        elif os.path.islink(item_path):
            os.unlink(item_path)
        elif os.path.isdir(item_path):
            removeDirectoryTree(item_path)  # Recursive call for subdirectories

    # After all contents are removed, delete the directory itself
    os.rmdir(path)


def getExpectedCue(CD: AudioCD, ExpectedArchivedFile: Path):
    """Generate an expected cue file contents string.

    :param CD: An AudioCD being processed.
    :param ExpectedArchivedFile: The expected archive file name.

    :returns: A string of the cue file contents.
    """
    from importlib.metadata import version

    CDTracks =  CD.getTrackInfo()

    DiscPerformer = ' '.join(CD.getDiscInfo().Artists)
    DiscTitle = CD.getTitle()
    if CD.hasNum():
        DiscTitle += f'Disc {CD.getNum()} - {CD.getNumTitle()}'

    ExpectedCue = f"""REM DISCID {CD.getDiscID().id}
REM COMMENT "dartt {version("dartt")}"
CATALOG {CD.getDiscID().mcn}
PERFORMER "{DiscPerformer}"
TITLE "{CD.getTitle()}"
FILE "{ExpectedArchivedFile}" WAVE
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

    return ExpectedCue


def getExpectedAudioArchivedPath(
        Config: config.Config,
        Track: AudioTrack,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
) -> Path:
    ArchivePath = Path(Config.getAudioArchiveDir())

    Result = (
        ArchivePath /
        f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
        f'{utils.sanitizeFilename(Track.Disc.Title)}'
    )

    if Track.Disc.DiscNum:
        Result = Result / Track.Disc.DiscNumTitle

    RipperExt = '.wav'

    TranscoderExt = ArchiveTranscoder.getFileExtension(RipperExt)

    Ext = TranscoderExt if ArchiveTranscoder.isLossless() else RipperExt

    return (
        Result /
        f'{Track.Number:>02}. {utils.sanitizeFilename(Track.Title)}{Ext}'
    )


def getExpectedAudioArchivedDiscPath(
        Config: config.Config,
        Disc: AudioCD,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
) -> Path:
    ArchivePath = Path(Config.getAudioArchiveDir())

    Result = (
        ArchivePath /
        f'{utils.sanitizeFilename(Disc.getArtists()[0])}' /
        f'{utils.sanitizeFilename(Disc.getTitle())}'
    )

    if Disc.hasNumTitle():
        Result = Result / Disc.getNumTitle()

    RipperExt = '.wav'

    TranscoderExt = ArchiveTranscoder.getFileExtension(RipperExt)

    Ext = TranscoderExt if ArchiveTranscoder.isLossless() else RipperExt

    return Result.with_suffix(Ext)


def getExpectedVideoDDArchivedPath(
        Config: config.Config,
        Disc: VideoDisc,
        Archiver: VideoArchiver,
        ArchiveTranscoder: VideoTranscoder,
    ) -> Path:
    ArchivePath = (
        Path(Config.getTVArchiveDir()) if Disc.isTV()
        else Path(Config.getMovieArchiveDir())
    )

    Name, Season = Disc.getNameAndSeason()

    Result = ArchivePath / f'{utils.sanitizeFilename(Name)}'

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    match Config.getVideoArchiveMode():
        case 'udf':
            Suffix = '.udx'
        case 'iso':
            Suffix = '.isx'
        case _:
            raise RuntimeError(
                f'Unsupported archive mode {Config.getVideoArchiveMode()}'
            )

    Result = Result / f'Disc {Disc.getNum()}{Suffix}'

    return Result


def getExpectedVideoMakeMKVConArchivedPath(
        Config: config.Config,
        Disc: VideoDisc,
        ArchiveMode: str,
        ArchiveTranscoder: VideoTranscoder,
) -> Path:
    ArchivePath = (
        Path(Config.getTVArchiveDir()) if Disc.isTV()
        else Path(Config.getMovieArchiveDir())
    )

    Name, Season = Disc.getNameAndSeason()

    Result = ArchivePath / f'{utils.sanitizeFilename(Name)}'

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    match ArchiveMode:
        case 'iso':
            Suffix = '.iso'
        case 'udf':
            Suffix = '.udf'
        case 'directory':
            Suffix = ''
        case _:
            raise RuntimeError(f'Unsupported archive mode {ArchiveMode}')

    Result = Result / f'Disc {Disc.getNum()}{Suffix}'
    return Result


def getExpectedAudioRippedPath(
        Config: config.Config, TempDir: Path, Track: AudioTrack, ExtraArgs=[]
) -> Path:
    RippedPath = TempDir / f'track{Track.Number:>02}.cdda.wav'
    if '-f' in ExtraArgs:
        RippedPath = RippedPath.with_suffix('.aiff')
    return RippedPath


def getExpectedAudioRippedDiscPath(
        Config: config.Config, TempDir: Path, Disc: AudioDisc, ExtraArgs=[]
) -> Path:
    return TempDir / 'rip.wav'


def getExpectedVideoDDRippedPath(Config: config.Config, TempDir: Path) -> Path:
    match Config.getVideoArchiveMode():
        case 'udf':
            Suffix = '.udx'
        case 'iso':
            Suffix = '.isx'
        case _:
            raise RuntimeError(
                f'Unsupported archive mode {Config.getVideoArchiveMode()}'
            )

    RippedPath = TempDir / f'disc{Suffix}'
    return RippedPath


def getExpectedVideoMakeMKVConRippedPath(
        Config: config.Config, TempDir: Path
) -> Path:
    RippedPath = TempDir / f'rip'
    RipMode = Config.getVideoRipMode()

    match RipMode:
        case 'iso':
            Suffix = '.iso'
        case 'udf':
            Suffix = '.udf'
        case 'directory' | 'tracks':
            Suffix = ''
        case _:
            raise RuntimeError(f'Unsupported rip mode {RipMode}')

    if Suffix:
        return RippedPath.with_suffix(Suffix)

    assert RipMode == 'directory' or RipMode == 'tracks'
    return RippedPath


def getExpectedAudioTranscodedPath(
        Config: config.Config,
        Track: AudioTrack,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
        Transcoder: AudioTranscoder,
) -> Path:
    Base = (
        Path(Config.getAudioArchiveDir())
        if Transcoder == ArchiveTranscoder
        else Path(Config.getAudioTranscodeDir())
    )

    Result = (
        Base /
        f'{utils.sanitizeFilename(Track.Disc.Artists[0])}' /
        f'{utils.sanitizeFilename(Track.Disc.Title)}'
    )

    if Track.Disc.DiscNum:
        Result = Result / f'Disc {Track.Disc.DiscNumTitle}'

    return (
        Result / (f'{Track.Number:>02}. ' +
                  f'{utils.sanitizeFilename(Track.Title)}.flac')
    )


def getExpectedAudioTranscodedDiscPath(
        Config: config.Config,
        Disc: AudioDisc,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
        Transcoder: AudioTranscoder,
) -> Path:
    Base = (
        Path(Config.getAudioArchiveDir())
        if Transcoder == ArchiveTranscoder
        else Path(Config.getAudioTranscodeDir())
    )

    Result = (
        Base /
        f'{utils.sanitizeFilename(Disc.getArtists()[0])}' /
        f'{utils.sanitizeFilename(Disc.getTitle())}'
    )

    if Disc.hasNumTitle():
        Result = Result / f'Disc {Disc.getNumTitle()}'

    return Result.with_suffix('.flac')


def getExpectedVideoTranscodedDiscPath(
        Config: config.Config,
        Disc: VideoDisc,
        Archiver: VideoArchiver,
        ArchiveTranscoder: VideoTranscoder,
        Ripper: VideoRipper,
        Transcoder: VideoTranscoder,
) -> Path:
    Base = (
        (
            Path(Config.getTVArchiveDir()) if Disc.isTV()
            else Path(Config.getMovieArchiveDir())
        ) if Transcoder == ArchiveTranscoder
        else
        (
            Path(Config.getTVTranscodeDir()) if Disc.isTV()
            else Path(Config.getMovieTranscodeDir())
        )
    )

    Name, Season = Disc.getNameAndSeason()

    Result = Base / f'{utils.sanitizeFilename(Name)}'

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    RipMode = Config.getVideoRipMode()
    RipperIsDD = Config.getVideoRipperType() == 'dd'

    match RipMode:
        case 'iso':
            Suffix = '.isx' if RipperIsDD else '.iso'
        case 'udf':
            Suffix = '.udx' if RipperIsDD else '.udf'
        case 'directory' | 'tracks':
            # track mode is nonsensical but this is only called during testing.
            Suffix = ''
        case _:
            raise RuntimeError(f'Unknown video disc rip mode {RipMode}')

    Result = Result / f'Disc {Disc.getNum()}{Suffix}'

    return Result


def getExpectedVideoTranscodedPath(
        Config: config.Config,
        Track: VideoTrack,
        Archiver: VideoArchiver,
        ArchiveTranscoder: VideoTranscoder,
        Transcoder: VideoTranscoder,
) -> Path:
    Base = (
        (
            Path(Config.getTVArchiveDir()) if Track.Disc.isTV()
            else Path(Config.getMovieArchiveDir())
        ) if Transcoder == ArchiveTranscoder
        else
        (
            Path(Config.getTVTranscodeDir()) if Track.Disc.isTV()
            else Path(Config.getMovieTranscodeDir())
        )
    )

    Name, Season = Track.Disc.getNameAndSeason()

    Result = Base / f'{utils.sanitizeFilename(Name)}'

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    Result = Result / f'{Track.Title}.mkv'

    return Result


def getExpectedAudioTagPath(
        Config: config.Config,
        Track: AudioTrack,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
) -> Path:
    ArchivedPath = getExpectedAudioArchivedPath(
        Config, Track, Archiver, ArchiveTranscoder
    )

    return (ArchivedPath.parent /
            f'{utils.sanitizeFilename(Track.Title)}.tags')


def getExpectedAudioTagDiscPath(
        Config: config.Config,
        Disc: AudioDisc,
        Archiver: AudioArchiver,
        ArchiveTranscoder: AudioTranscoder,
) -> Path:
    ArchivedPath = getExpectedAudioArchivedDiscPath(
        Config, Disc, Archiver, ArchiveTranscoder
    )

    Name = utils.sanitizeFilename(Disc.getTitle())
    if Disc.hasNumTitle():
        Name = utils.sanitizeFilename(Disc.getNumTitle())

    return (ArchivedPath.parent / f'{Name}.tags')


def getExpectedVideoTagDiscPath(
        Config: config.Config,
        Disc: VideoDisc,
        Archiver: VideoArchiver,
        ArchiveTranscoder: VideoTranscoder,
) -> Path:
    ArchivedPath = Archiver.getArchivedDiscPath(Disc, ArchiveTranscoder)
    DiscName = f'Disc {Disc.getNum()}'
    return (ArchivedPath.parent / f'{utils.sanitizeFilename(DiscName)}.tags')


def getExpectedVideoTagPath(
        Config: config.Config,
        Track: VideoTrack,
        Archiver: VideoArchiver,
        ArchiveTranscoder: VideoTranscoder,
) -> Path:
    Base = (
        Path(Config.getTVArchiveDir()) if Track.Disc.isTV()
        else Path(Config.getMovieArchiveDir())
    )

    Name, Season = Track.Disc.getNameAndSeason()

    Result = (
        Base /
        f'{utils.sanitizeFilename(Name)}'
    )

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    Result = Result / f'Disc {Track.Disc.getNum()}' / f'{Track.Title}.tags'

    return Result


def getExpectedBDInfoDict(
        Disc: BluRay
) -> dict:

    Name, Season = Disc.getNameAndSeason()

    Info = {
        'type': 'bluray',
        'content': 'movie',
        'name': Name,
        'num': str(Disc.getNum()),
        'tracks': Disc.getTracks(),
    }

    if Season:
        Info['season'] = Season
        Info['content'] = 'tv'

    return Info


def getExpectedBDCollectionInfoDict(
        Disc: BluRay
) -> dict:

    Name, Season = Disc.getNameAndSeason()

    Info = {
        'type': 'bluray',
        'content': 'movie',
        'name': Name,
        'num': str(Disc.getNum()),
    }

    # Convert track info to serialized form.
    SerializedTracks = list()
    for Track in Disc.getTracks():
        SerializedTrack = {
            'number': Track.Number,
            'source': Track.SourceFile,
            'ripped': str(Track.RippedPath),
        }
        SerializedTracks.append(SerializedTrack)

    Info['tracks'] = SerializedTracks

    if Season:
        Info['season'] = Season
        Info['content'] = 'tv'

    return Info


def getExpectedBDCollectionInfoPath(
        Config: config.Config,
        Disc: BluRay,
) -> dict:

    Name, Season = Disc.getNameAndSeason()

    Base = Config.getTVArchiveDir() if Disc.isTV() else Config.getMovieArchiveDir()
    Result = (
        Path(Base) / f'{utils.sanitizeFilename(Name)}'
    )

    if Season:
        Result = Result / f'{utils.sanitizeFilename(Season)}'

    Result = Result / f'Disc {Disc.getNum()}.info'

    return Result / 'discinfo.toml'


def getExpectedBDInfoXML(
        Disc: BluRay
) -> dict:

    Name, Season = Disc.getNameAndSeason()
    if Season:
        Name += f' ; {Season}'

    XML = {
        'disclib': {
            'di:discinfo': {
                'di:title': {
                    'di:name': Name,
                    'di:setNumber': str(Disc.getNum())
                },
            },
        },
    }
    return XML


def getExpectedISOOutput(Tree: MockFSTree):
    print(f'getExpectedISOOutput')
    with TemporaryDirectory() as TempDir:
        ExpectedFile = Path(TempDir) / 'expected'
        print(f'ExpectedFile: {ExpectedFile}')
        with open(ExpectedFile, 'w') as ExpectedOut:
            print(f'Tree.Root: {Tree.getRoot()}')
            for Root, Dirs, Files in Tree.getRoot().walk():
                print(f'Root: {Root} Dirs: {Dirs} Files: {Files}')
                for File in Files:
                    FilePath = Root / File
                    print(f'FilePath: {FilePath}')
                    if FilePath.is_relative_to(
                            Tree.getRoot() / 'FAKE_BD'
                    ):
                        # Encrypted BD image
                        FileName = str(
                            (Root / File).relative_to(
                                Tree.getRoot() / 'FAKE_BD'
                            )
                        )
                    else:
                        # MakeMKV image
                        FileName = str(
                            (Root / File).relative_to(
                                Tree.getRoot()
                            )
                        )

                    ExpectedOut.write(FileName + '\n')

        with open(ExpectedFile, 'r') as ExpectedIn:
            Expected = ExpectedIn.read()

    return Expected


def getExpectedUDFOutput(Tree: MockFSTree):
    with TemporaryDirectory() as TempDir:
        ExpectedFile = Path(TempDir) / 'expected'
        with open(ExpectedFile, 'w') as ExpectedOut:
            for Root, Dirs, Files in Tree.getRoot().walk():
                for File in Files:
                    FilePath = Root / File
                    if FilePath.is_relative_to(
                            Tree.getRoot() / 'FAKE_BD'
                    ):
                        # Encrypted BD image
                        FileName = str(
                            (Root / File).relative_to(
                                Tree.getRoot() / 'FAKE_BD'
                            )
                        )
                    else:
                        # MakeMKV image
                        FileName = str(
                            (Root / File).relative_to(
                                Tree.getRoot()
                            )
                        )

                    ExpectedOut.write(FileName + '\n')

        with open(ExpectedFile, 'r') as ExpectedIn:
            Expected = ExpectedIn.read()

    return Expected


def getExpectedTVTracks(
        Config: config.Config, BD: VideoDisc, Dir: Path
) -> list[VideoTrack]:

    Tracks = [
        VideoTrack(
            Config,
            BD,
            0,
            '00007.mpls',
            Dir / 'FakeBD - Season 1_t00.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            1,
            '00003.mpls',
            Dir / 'FakeBD - Season 1_t01.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            2,
            '00002.mpls',
            Dir / 'FakeBD - Season 1_t02.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            3,
            '00001.mpls',
            Dir / 'FakeBD - Season 1_t03.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            4,
            '00008.mpls',
            Dir / 'FakeBD - Season 1_t04.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            5,
            '00004.mpls',
            Dir / 'FakeBD - Season 1_t05.mkv'
        ),
    ]

    return Tracks


def getExpectedMovieTracks(
        Config: config.Config, BD: VideoDisc, Dir: Path
) -> list[VideoTrack]:
    Tracks = [
        VideoTrack(
            Config,
            BD,
            0,
            '00007.mpls',
            Dir / 'FakeBD_t00.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            1,
            '00003.mpls',
            Dir / 'FakeBD_t01.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            2,
            '00002.mpls',
            Dir / 'FakeBD_t02.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            3,
            '00001.mpls',
            Dir / 'FakeBD_t03.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            4,
            '00008.mpls',
            Dir / 'FakeBD_t04.mkv'
        ),
        VideoTrack(
            Config,
            BD,
            5,
            '00004.mpls',
            Dir / 'FakeBD_t05.mkv'
        ),
    ]

    return Tracks


def getExpectedBDTracks(
        Config: config.Config, BD: VideoDisc, Dir: Path
) -> list[VideoTrack]:
    return (
        getExpectedTVTracks(Config, BD, Dir) if BD.isTV()
        else getExpectedMovieTracks(Config, BD, Dir)
    )


def getFileContents(File: Path):
    assert File.exists()
    assert File.is_file()

    with open(File, 'r') as FileIn:
        Contents = FileIn.read()

    return Contents
