from contextlib import chdir
import enum
import getpass
import logging
from pathlib import Path
import pyudev
import shutil
import subprocess
import time
from typing import List, Optional, Tuple

import dartt.config as config
import dartt.disc as disc
import dartt.optical as optical
import dartt.utils as utils

class MessageKind(enum.Flag):
    """
    The part of the makemkvcon message before the first color.
    """
    DRV = enum.auto()
    """Drive"""
    MSG = enum.auto()
    """Message"""
    CINFO = enum.auto()
    """Disc Info"""
    SINFO = enum.auto()
    """Stream Info"""
    TCOUNT = enum.auto()
    """Title Count"""
    TINFO = enum.auto()
    """Title Info"""
    PRGV = enum.auto()
    """Progress Bar Value"""
    PRGC = enum.auto()
    """Progress Bar Current Progress on Title"""
    PRGT = enum.auto()
    """Progress Bar Total Progress on Title"""


class DriveState(enum.IntEnum):
    """
    Drive state from DRV messages.
    """
    EmptyClosed = 0
    EmptyOpen = 1
    Inserted = 2
    Loading = 3
    NoDrive = 256
    Unmounting = 257
    Unknown = 999

    @classmethod
    def _missing_(cls, value):
        logging.debug(f"Undefined drive status {value} in {cls}")
        return cls.Unknown


class DriveKind(enum.Enum):
    """
    Kind of drive from DRV messages.
    """
    CD = 0
    DVD = 1
    BD_TYPE1 = 12
    BD_TYPE2 = 28
    """Both 12 and 28 are blu ray drives.
    Note: Not sure what the difference is.
    """

    @classmethod
    def _missing_(cls, value):
        logging.debug(f"Undefined drive kind {value} in {cls}")
        return cls.CD


class MessageID(enum.IntEnum):
    """
    Known MakeMKV Message Codes
    """

    LIBMKV_TRACE = 1002
    """LIBMKV_TRACE: %1
    - "Exception: Error in p->FetchFrames(1,false)"
    """
    VERSION_INFO = 1005
    """%1 started"""
    GENERIC_INFO = 1011
    """%1"""
    READ_ERROR = 2003
    """Error '%1' occurred while reading '%2' at offset '%3'
    Indicates (mostly non-fatal) Read Error
    """
    WRITE_ERROR = 2019
    """Error '%1' occurred while creating '%2'
    Indicates (mostly fatal) Write Error
    """
    COMPLEX_MULTIPLEX = 3024
    """Complex multiplex encountered
    Usually takes more time to process.
    """
    TITLE_SKIPPED = 3025
    TITLE_ADDED = 3028
    AUDIO_SKIPPED_EMPTY = 3034
    """Audio stream #%1 in title #%2 looks empty and was skipped"""
    SUBTITLE_SKIPPED_IDENTICAL = 3030
    """Subtitle stream #%1 is identical to stream #%2 and was skipped"""
    FILE_ADDED = 3307
    """File %1 was added as title #%2"""
    RIP_TITLE_ERROR = 5003
    """Failed to save title %1 to file %2"""
    RIP_COMPLETED = 5004
    """%1 titles saved, %2 failed"""
    RIP_DISC_OPEN_ERROR = 5010
    """Failed to open disc (mostly fatal)"""
    RIP_SUMMARY_BEFORE = 5014
    """Saving %1 titles into directory %2"""
    RIP_SUMMARY_AFTER = 5037
    """Copy complete. %1 titles saved, %2 failed."""
    EVALUATION_PERIOD_EXPIRED_INFO = 5052
    """Evaluation period has expired.
    Please purchase an activation key if you've found this application useful.
    You may still use all free functionality without any restrictions.
    """
    EVALUATION_PERIOD_EXPIRED_APP_TOO_OLD = 5021
    """This application version is too old.  Please download the latest version
    at http://www.makemkv.com/ or enter a registration key to continue using
    the current version.
    """
    EVALUATION_PERIOD_EXPIRED_SHAREWARE = 5055
    """Evaluation period has expired, shareware functionality unavailable."""

    RIP_BACKUP_FAILED_PRE = 5096
    RIP_BACKUP_FAILED = 5080
    """Backup Mode Failed."""


class AttributeID(enum.IntEnum):
    """Code indicating the value type."""
    Unknown=0,
    Type=1,
    Name=2,
    LangCode=3,
    LangName=4,
    CodecId=5,
    CodecShort=6,
    CodecLong=7,
    ChapterCount=8,
    Duration=9,
    DiskSize=10,
    DiskSizeBytes=11,
    StreamTypeExtension=12,
    Bitrate=13,
    AudioChannelsCount=14,
    AngleInfo=15,
    SourceFileName=16,
    AudioSampleRate=17,
    AudioSampleSize=18,
    VideoSize=19,
    VideoAspectRatio=20,
    VideoFrameRate=21,
    StreamFlags=22,
    DateTime=23,
    OriginalTitleId=24,
    SegmentsCount=25,
    SegmentsMap=26,
    OutputFileName=27,
    MetadataLanguageCode=28,
    MetadataLanguageName=29,
    TreeInfo=30,
    PanelTitle=31,
    VolumeName=32,
    OrderWeight=33,
    OutputFormat=34,
    OutputFormatDescription=35,
    SeamlessInfo=36,
    PanelText=37,
    MkvFlags=38,
    MkvFlagsText=39,
    AudioChannelLayoutName=40,
    OutputCodecShort=41,
    OutputConversionType=42,
    OutputAudioSampleRate=43,
    OutputAudioSampleSize=44,
    OutputAudioChannelsCount=45,
    OutputAudioChannelLayoutName=46,
    OutputAudioChannelLayout=47,
    OutputAudioMixDescription=48,
    Comment=49,
    OffsetSequenceId=50,


class DiscType(enum.IntEnum):
    """Disc type from CINFO."""
    DVD=6206;
    BRAY=6209;
    HDDVD=6212;


class DiskFSFlag(enum.IntEnum):
    """Flags indicating disc contents."""
    DvdFilesPresent=1;
    HdvdFilesPresent=2;
    BlurayFilesPresent=4;
    AacsFilesPresent=8;
    BdsvmFilesPresent=16;


class StreamFlag(enum.IntEnum):
    """Flags indicating stream contents."""
    DirectorsComments=1;
    AlternateDirectorsComments=2;
    ForVisuallyImpaired=4;
    CoreAudio=256;
    SecondaryAudio=512;
    HasCoreAudio=1024;
    DerivedStream=2048;
    ForcedSubtitles=4096;
    ProfileSecondaryStream=16384;
    OffsetSequenceIdPresent=32768;


class MakeMKVCon:
    def __init__(self, Config: config.Config, Command: str, TempDir: Path):
        self._Config = Config
        self._MakeMKVCon = Command
        self._TempDir = TempDir

    def getTrackInfo(
            self,
            Device: optical.OpticalDrive,
            Disc: disc.VideoDisc,
            Dir: Path,
    ) -> list[disc.VideoTrack]:
        DiscTitle = None
        Tracks = list()

        Cmd = [
            self._MakeMKVCon,
            f'--robot',
            f'--messages=-stdout',
            f'info',
            f'dev:{Device.path}',
        ]
        Output = utils.captureCommand(' '.join(Cmd))

        TrackPlayList = None
        TrackMKV = None
        for line in Output.splitlines():
            line = line.strip()

            MsgType, Msg = line.split(':', maxsplit=1)

            if MsgType not in MessageKind.__members__:
                raise RuntimeErro(f'Unknown message {MsgType}:{Msg}')
            MsgType = MessageKind[MsgType]

            TitleCount = 0
            match MsgType:
                case MessageKind.TCOUNT:
                    # TCOUNT:<title count>
                    TitleCount = int(Msg)
                case MessageKind.CINFO:
                    # CINFO:<id>,<code>,<text>
                    ID, Code, Text = Msg.split(',', maxsplit=4)
                    Text = Text.strip('"')

                    ID = AttributeID(int(ID))

                    match ID:
                        case AttributeID.Name:
                            DiscTitle = Text
                case MessageKind.TINFO:
                    # TINFO:<num>,<id>,<code>,<text>
                    TrackNum, ID, Code, Text = Msg.split(',', maxsplit=3)
                    Text = Text.strip('"')

                    ID = AttributeID(int(ID))

                    match ID:
                        case AttributeID.SourceFileName:
                            assert Code == '0'
                            TrackPlayList = Text
                        case AttributeID.OutputFileName:
                            assert Code == '0'
                            TrackMKV = Text
                    if TrackPlayList and TrackMKV:
                        Track = disc.VideoTrack(
                            self._Config,
                            Disc,
                            int(TrackNum),
                            TrackPlayList,
                            Dir / TrackMKV
                        )
                        Tracks.append(Track)
                        TrackPlayList = None
                        TrackMKV = None
                case MessageKind.SINFO:
                    # SINFO:<track num>,<stream num>,<id>,<code>,<text>
                    TrackNum, StreamNum, ID, Code, Text = Msg.split(
                        ',', maxsplit=4
                    )

                    ID = AttributeID(int(ID))
                case _:
                    continue

        assert Tracks

        return Tracks

    def backupFromDisc(
            self,
            Device: optical.OpticalDrive,
            Disc: disc.VideoDisc,
    ) -> Path:
        with chdir(self._TempDir):
            OutputDir = self._TempDir / 'backup'
            Cmd = [
                self._MakeMKVCon,
                f'backup',
                f'--decrypt',
                f'disc:{Device.path}',
                f'{OutputDir}',
            ]
            subprocess.run(Cmd)

            assert OutputDir.exists()
            assert OutputDir.is_dir()

            return OutputDir

    def _rip(
            self,
            Source: str,
            Disc: disc.VideoDisc,
            Tracks: list[disc.VideoTrack],
    ) -> list[disc.VideoTrack]:
        with chdir(self._TempDir):
            OutputDir = self._TempDir / 'rip'

            Cmd = [
                self._MakeMKVCon,
                '--messages=-stdout',
                '--progress=-same',
                f'mkv',
                Source,
                f'all',
                str(OutputDir),
            ]
            subprocess.run(Cmd)

            assert OutputDir.exists()
            assert OutputDir.is_dir()

            RippedTracks = list()
            for Track in Tracks:
                OutputFile = OutputDir / Track.RippedPath.name
                RippedTracks.append((Track, OutputFile))

            return RippedTracks

    def ripFromDisc(
            self,
            Device: optical.OpticalDrive,
            Disc: disc.VideoDisc,
            Tracks: list[disc.VideoTrack],
    ) -> list[disc.VideoTrack]:
        return self._rip(f'disc:{Device.path}', Disc, Tracks)

    def ripFromDirectory(
            self,
            SourceDir: Path,
            Disc: disc.VideoDisc,
            Tracks: list[disc.VideoTrack],
    ) -> list[disc.VideoTrack]:
        RippedTracks = self._rip(f'disc:{SourceDir}', Disc, Tracks)
        RippedSourceDir = SourceDir / 'BDMV' / 'PLAYLIST'

        # TODO: Update when DVD is supported.
        import dartt.bluray as bluray
        assert isinstance(Disc, bluray.BluRay)

        # Update source to point to directory from which we ripped.
        for RippedTrack, Path in RippedTracks:
            RippedTrack.SourceFile = str(
                RippedSourceDir / RippedTrack.SourceFile
            )

        return RippedTracks
