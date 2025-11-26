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

import argparse
from collections.abc import Iterable
import discid
from enum import Enum
import logging
from multiprocessing import Pool
from pathlib import Path
import pyudev
import shutil
import sys
from tempfile import  TemporaryDirectory
from typing import List

import dartt.archiver as archiver
import dartt.collection as collection
import dartt.config as config
import dartt.device as device
import dartt.disc as disc
import dartt.musicbrainz as mb
import dartt.optical as optical
import dartt.ripper as ripper
import dartt.tagger as tagger
import dartt.transcoder as transcoder


def parseArgs(
        Args: Iterable
) -> argparse.Namespace:
    Parser = argparse.ArgumentParser(
        prog='dartt',
        description='Disc Archive, Rip, Transcode and Tag'
    )

    Parser.add_argument(
        '--msg-level',
        choices=['debug', 'info', 'warning', 'error'],
        default='error'
    )

    Parser.add_argument(
        '--config',
        action='store_true'
    )

    Parser.add_argument(
        '--batch',
        action='store_true'
    )

    Parser.add_argument(
        '--id',
        action='store_true',
        default=False
    )

    from importlib.metadata import version
    Parser.add_argument(
        '--version',
        action='version',
        version=f'dartt {version("dartt")}'
    )

    return Parser.parse_args(Args)


def populateArchiveFromTranscode(
        Config: config.Config,
        Media: disc.Disc,
        Archiver,
        ArchiveTranscoder,
        Transcoder
) -> bool:
    if Media.isAudio():
        # See if we have transcoded tracks available and populate the
        # archive tracks if we can.
        CreatedArchivedTracks = list()
        for TrackInfo in Media.getTrackInfo():
            Track = disc.AudioTrack(TrackInfo)

            ArchivedPath = Archiver.getArchivedPath(
                Track,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedPath(
                Track, ArchivedPath, Path(Config.getTranscodeDir(Media))
            )

            # Populate the archive if the transcode is compatible and the
            # archive doesn't exist.
            if (not ArchivedPath.exists() and TranscodedPath.exists() and
                ArchivedPath.name == TranscodedPath.name):
                if Config.getAudioTranscoderType() == 'cp':
                    print(f'  Copying {TranscodedPath} -> {ArchivedPath}')
                    ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(TranscodedPath, ArchivedPath)

                    CreatedArchivedTracks.append(Track)
                elif Config.getAudioTranscoderType() == 'ln':
                    print(f'  Moving {TranscodedPath} -> {ArchivedPath}')
                    print(f'  Linking {TranscodedPath} -> {ArchivedPath}')
                    ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(TranscodedPath, ArchivedPath)
                    TranscodedPath.symlink_to(ArchivedPath)

                    CreatedArchivedTracks.append(Track)

        return len(CreatedArchivedTracks) == len(Media.getTrackInfo())
    else:
        RipMode = Config.getVideoRipMode()
        ArchiveMode = Config.getVideoArchiveMode()

        if not Config.shouldRipDisc(Media) or RipMode != ArchiveMode:
            # We can't create the archive from the transcoded rip if we
            # didn't archive the same thing we ripped.
            return False

        # See if we have transcoded discs available and populate the
        # archive discs if we can.
        ArchivedPath = Archiver.getArchivedDiscPath(
            Media,
            ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
        )
        TranscodedPath = Transcoder.getTranscodedDiscPath(
            Media, ArchivedPath, Path(Config.getTranscodeDir(Media))
        )

        # Populate the archive if the transcode is compatible and the
        # archive doesn't exist.
        if (not ArchivedPath.exists() and TranscodedPath.exists() and
            ArchivedPath.name == TranscodedPath.name):
            if Config.getVideoTranscoderType() == 'cp':
                print(f'  Copying {TranscodedPath} -> {ArchivedPath}')
                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                if TranscodedPath.is_file():
                    shutil.copy2(TranscodedPath, ArchivedPath)
                else:
                    assert TranscodedPath.is_dir()
                    shutil.copytree(TranscodedPath, ArchivedPath)
                return True
            elif Config.getVideoTranscoderType() == 'ln':
                print(f'  Moving {TranscodedPath} -> {ArchivedPath}')
                print(f'  Linking {TranscodedPath} -> {ArchivedPath}')
                ArchivedPath.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(TranscodedPath, ArchivedPath)
                TranscodedPath.symlink_to(ArchivedPath)
                return True

    return False


def processAudioTrack(
        Config: config.Config,
        Track: disc.AudioTrack,
        Archiver: archiver.AudioArchiver,
        ArchiveTranscoder: transcoder.AudioTranscoder,
        Transcoder: transcoder.AudioTranscoder,
        Tagger: tagger.AudioTagger,
):
    ArchivedPath = Archiver.getArchivedPath(
        Track, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedPath(
        Track, ArchivedPath, Path(Config.getAudioTranscodeDir())
    )

    assert ArchivedPath.exists()
    assert not TranscodedPath.exists()

    print(f'Transcoding {Track.Title} to {TranscodedPath}')

    TrackTranscoder = Transcoder

    if ArchivedPath.name == TranscodedPath.name:
        if (
                not isinstance(
                    Transcoder, transcoder.LinkAudioTranscoder
                ) and not isinstance(
                    Transcoder, transcoder.CopyAudioTranscoder
                )
        ):
            # We cannot run a transcoder on a transcoded file, so
            # use a copy transcoder.
            TrackTranscoder = transcoder.createAudioTranscoderFromType(
                Config, 'cp', '/usr/bin/cp'
            )

    TranscodedPath = TrackTranscoder.transcode(
        Track, ArchivedPath, Path(Config.getAudioTranscodeDir())
    )
    assert TranscodedPath.exists()
    Tagger.tag(Track, TranscodedPath)


def processVideoDisc(
        Config: config.Config,
        Disc: disc.VideoDisc,
        Archiver: archiver.VideoArchiver,
        ArchiveTranscoder: transcoder.VideoTranscoder,
        Transcoder: transcoder.VideoTranscoder,
        Tagger: tagger.VideoTagger,
):
    ArchivedPath = Archiver.getArchivedDiscPath(
        Disc, ArchiveTranscoder.getFileExtension(Archiver.getFileExtension())
    )
    TranscodedPath = Transcoder.getTranscodedDiscPath(
        Disc, ArchivedPath, Path(Config.getTranscodeDir(Disc))
    )

    assert ArchivedPath.exists()
    assert not TranscodedPath.exists()

    Name, Season = Disc.getNameAndSeason()
    DiscNum = Disc.getNum()

    Title = (
        f'{Name} ; {Season} - disc {DiscNum}' if Season
        else f'{Name} - {DiscNum}'
    )

    print(f'Transcoding {Title} to {TranscodedPath}')

    DiscTranscoder = Transcoder

    if ArchivedPath.name == TranscodedPath.name:
        if (
                not isinstance(
                    Transcoder, transcoder.LinkVideoTranscoder
                ) and not isinstance(
                    Transcoder, transcoder.CopyVideoTranscoder
                )
        ):
            # We cannot run a transcoder on a transcoded file, so
            # use a copy transcoder.
            DiscTranscoder = transcoder.createVideoTranscoderFromType(
                Config, 'cp', '/usr/bin/cp'
            )

    TranscodedPath = DiscTranscoder.transcodeDisc(
        Disc, ArchivedPath, Path(Config.getTranscodeDir(Disc))
    )

    assert TranscodedPath.exists()
    Tagger.tagDisc(Disc, TranscodedPath)


def processCollection(
    Config: config.Config,
    Coll: collection.Collection,
):
    with Pool() as CollectionPool:
        TracksToProcess = list()

        Archiver = archiver.createAudioArchiver(Config)
        ArchiveTranscoder = transcoder.createAudioArchiveTranscoder(Config)
        Transcoder = transcoder.createAudioTranscoder(Config)
        Tagger = tagger.createAudioTagger(Config)

        for MusicDisc in Coll.getAudioDiscs():
            if populateArchiveFromTranscode(
                    Config, MusicDisc, Archiver, ArchiveTranscoder, Transcoder
            ):
                # All archived and transcoded tracks exist.  Exit.
                print('Updated complete archive')

            for TrackInfo in MusicDisc.getTrackInfo():
                Track = disc.AudioTrack(TrackInfo)
                ArchivedPath = Archiver.getArchivedPath(
                    Track,
                    ArchiveTranscoder.getFileExtension(
                        Archiver.getFileExtension()
                    ),
                )
                TranscodedPath = Transcoder.getTranscodedPath(
                    Track, ArchivedPath, Path(Config.getTranscodeDir(MusicDisc))
                )

                if not ArchivedPath.exists():
                    print(
                        f'WARNING: Archive of {TrackInfo.Title} from '
                        f'{MusicDisc.getTitle()} does not exist'
                    )
                    continue

                if TranscodedPath.exists():
                    continue

                TracksToProcess.append(
                    (
                        disc.AudioTrack(TrackInfo),
                        Archiver,
                        ArchiveTranscoder,
                        Transcoder,
                        Tagger
                    )
                )

        VideosToProcess = list()

        Archiver = archiver.createVideoArchiver(Config)
        ArchiveTranscoder = transcoder.createVideoArchiveTranscoder(Config)
        Transcoder = transcoder.createVideoTranscoder(Config)
        Tagger = tagger.createVideoTagger(Config)

        RipMode = Config.getVideoRipMode()
        ArchiveMode = Config.getVideoArchiveMode()
        TranscoderType = Config.getVideoTranscoderType()

        for VideoDisc in Coll.getVideoDiscs():
            # Try to create a missing archive from the transcoded file.
            if populateArchiveFromTranscode(
                    Config, VideoDisc, Archiver, ArchiveTranscoder, Transcoder
            ):
                # All archived and transcoded tracks exist.  Exit.
                print('Updated complete archive')

            # Try to create the transcoded file from the archive.

            if not Config.shouldRipDisc(VideoDisc):
                # Transcode isn't a disc image, can't create it directly from
                # the archive.
                print('Rip is not a disc image, cannot create transcode from archive')
                continue

            ArchivedPath = Archiver.getArchivedDiscPath(
                VideoDisc,
                ArchiveTranscoder.getFileExtension(Archiver.getFileExtension()),
            )
            TranscodedPath = Transcoder.getTranscodedDiscPath(
                VideoDisc, ArchivedPath, Path(Config.getTranscodeDir(VideoDisc))
            )

            print(
                f'Trying to create transcode {TranscodedPath} from archive '
                f'{ArchivedPath}'
            )

            if TranscodedPath.exists():
                print(f'Transcoded path {TranscodedPath} already exists')
                continue

            if not ArchivedPath.exists():
                print(f'WARNING: Archive {ArchivedPath} does not exist')
                continue

            if RipMode != ArchiveMode:
                # We archived a different format from the rip, so can't create
                # the transcode from the archive.
                print('Transcode is a different format than archive')
                continue

            Name, Season = VideoDisc.getNameAndSeason()
            DiscNum = VideoDisc.getNum()

            Title = (
                f'{Name} ; {Season} - disc {DiscNum}' if Season
                else f'{Name} - {DiscNum}'
            )


            VideosToProcess.append(
                (VideoDisc, Archiver, ArchiveTranscoder, Transcoder, Tagger)
            )

        def handleError(Error):
            print('ERROR')
            print(Error, flush=True)

        print(f'Processing {len(TracksToProcess)} tracks')
        Results = list()
        for Info in TracksToProcess:
            Track, Archiver, ArchiveTranscoder, Transcoder, Tagger = Info
            Results.append(
                CollectionPool.apply_async(
                    processAudioTrack,
                    (
                        Config,
                        Track,
                        Archiver,
                        ArchiveTranscoder,
                        Transcoder,
                        Tagger,
                    ),
                    error_callback=handleError,
                )
            )

        print(f'Processing {len(VideosToProcess)} discs')
        for Info in VideosToProcess:
            Disc, Archiver, ArchiveTranscoder, Transcoder, Tagger = Info
            Results.append(
                CollectionPool.apply_async(
                    processVideoDisc,
                    (
                        Config,
                        Disc,
                        Archiver,
                        ArchiveTranscoder,
                        Transcoder,
                        Tagger,
                    ),
                    error_callback=handleError,
                )
            )

        for Result in Results:
            Result.wait()
            assert Result.successful()

    CollectionPool.join()


def archiveDisc(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        Archiver: archiver.Archiver,
        ArchiveTranscoder: transcoder.Transcoder,
        Tagger: tagger.Tagger,
) -> Path:
    print('Media archive disc')
    ArchivedPath = Archiver.archiveDisc(
        Device, Media, TempDir, ArchiveTranscoder, Tagger
    )
    return ArchivedPath


def ripDisc(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        Archiver: archiver.Archiver,
        ArchiveTranscoder: transcoder.Transcoder,
        Ripper: ripper.Ripper,
) -> Path:
    print('Media rip disc')
    RippedPath = Ripper.ripDisc(Device, Media, Archiver, ArchiveTranscoder)
    return RippedPath

def transcodeDisc(
        Config: config.Config,
        Media: disc.Disc,
        RippedPath: Path,
        Transcoder: transcoder.Transcoder,
        Tagger: tagger.Tagger,
) -> Path:
    print('Media transcode disc')
    print(f'Ripped path: {RippedPath}')

    TranscodedPath = Transcoder.transcodeDisc(
        Media, RippedPath, Path(Config.getTranscodeDir(Media))
    )
    Tagger.tagDisc(Media, TranscodedPath)

    return TranscodedPath

def archiveTracks(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        Archiver: archiver.Archiver,
        ArchiveTranscoder: transcoder.Transcoder,
        Tagger: tagger.Tagger,
) -> tuple[disc.Track, Path]:
    print('Media archive tracks')
    ArchivedTracks = Archiver.archive(
        Device, Media, TempDir, ArchiveTranscoder, Tagger
    )

    return ArchivedTracks

def ripTracks(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        Archiver: archiver.Archiver,
        ArchiveTranscoder: transcoder.Transcoder,
        Ripper: ripper.Ripper,
) -> tuple[disc.Track, Path]:
    print('Media rip tracks')
    RippedItems = Ripper.rip(Device, Media, Archiver, ArchiveTranscoder)
    return RippedItems

def transcodeTracks(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        RippedItems: tuple[disc.Track, Path],
        Transcoder: transcoder.Transcoder,
        Tagger: tagger.Tagger,
) -> tuple[disc.Track, Path]:
    print('Media transcode tracks')
    print(f'Ripped items: {RippedItems}')

    TranscodedItems = list()
    if RippedItems:
        logging.debug(f'Ripped items: {RippedItems}')
        TracksToProcess = RippedItems

        for Track, TrackPath in RippedItems:
            TranscodedPath = Transcoder.transcode(
                Track, TrackPath, Path(Config.getTranscodeDir(Media))
            )
            Tagger.tag(Track, TranscodedPath)
            TranscodedItems.append((Track, TranscodedPath))

    return RippedItems

def processDisc(
        Config: config.Config,
        Device: optical.OpticalDrive,
        Media: disc.Disc,
        TempDir: Path,
        Archiver: archiver.Archiver,
        ArchiveTranscoder: transcoder.Transcoder,
        Ripper: ripper.Ripper,
        Transcoder: transcoder.Transcoder,
        Tagger: tagger.Tagger,
):
    TranscoderType = Config.getTranscoderType(Media)
    ArchiveTranscoderType = Config.getArchiveTranscoderType(Media)

    ArchiveMode = Config.getArchiveMode(Media)
    RipMode = Config.getRipMode(Media)

    def compatibleTranscoder():
        # Is the transcoder going to create its output from the archive?
        if TranscoderType == ArchiveTranscoderType:
            return True
        if TranscoderType == 'cp':
            return True
        if TranscoderType == 'ln':
            return True

        return False

    if Config.shouldArchiveDisc(Media):
        ArchivedPath = archiveDisc(
            Config, Device, Media, TempDir, Archiver, ArchiveTranscoder, Tagger
        )
        if Config.shouldRipDisc(Media):
            if compatibleTranscoder() and ArchiveMode == RipMode:
                # Collection processing will take care of transcoding.
                return
    else:
        ArchivedTracks = archiveTracks(
            Config, Device, Media, TempDir, Archiver, ArchiveTranscoder, Tagger
        )
        if not Config.shouldRipDisc(Media):
            if compatibleTranscoder() and ArchiveMode == RipMode:
                # Collection processing will take care of transcoding.
                return

    if Config.shouldRipDisc(Media):
        RippedPath = ripDisc(
            Config,
            Device,
            Media,
            TempDir,
            Archiver,
            ArchiveTranscoder,
            Ripper,
        )
        transcodeDisc(Config, Media, RippedPath, Transcoder, Tagger)
        return

    RippedTracks = ripTracks(
        Config,
        Device,
        Media,
        TempDir,
        Archiver,
        ArchiveTranscoder,
        Ripper,
    )

    transcodeTracks(
        Config, Device, Media, TempDir, RippedTracks, Transcoder, Tagger
    )


def processDevice(
    Config: config.Config,
    Device: optical.OpticalDrive,
    Coll: collection.Collection,
    Args: argparse.Namespace,
):
    if Args.id:
        DiscID = discid.read(Device.path)
        print(f'Disc ID: {DiscID.id}')
    else:
        try:
            print('Device open')
            Media = Device.open()
        except device.DeviceNotReadyError as RE:
            print(str(RE))
            return

        Archiver = Media.getArchiver(Config)
        ArchiveTranscoder = Media.getArchiveTranscoder(Config)
        Transcoder = Media.getTranscoder(Config)
        Tagger = Media.getTagger(Config)

        if populateArchiveFromTranscode(
                Config, Media, Archiver, ArchiveTranscoder, Transcoder
        ):
            # All archived and transcoded tracks exist.  Exit.
            print('Updated complete archive')
            Coll.addDisc(Media)

            print('Device eject')
            Device.eject()
            return

        TempDir = Path('/tmp')
        Usage = shutil.disk_usage(TempDir)
        FreeSpace = Usage.free
        AlternateTempDirs = [Path.home() / 'tmp', Path('/var/tmp')]
        while FreeSpace < Device.size:
            if not AlternateTempDirs:
                raise RuntimeError(
                    f'Insufficient space to rip media of size {Device.size}'
                )
            NewTempDir = AlternateTempDirs.pop()
            print(
                f'{TempDir} size {FreeSpace} < media size {Device.size}, trying '
                f'{NewTempDir}'
            )
            TempDir = NewTempDir
            Usage = shutil.disk_usage(TempDir)
            print(f'Disk usage: {Usage}')
            FreeSpace = Usage.free
            print(f'Media size {Device.size} Free space: {FreeSpace}')

        if not TempDir.exists():
            TempDir.mkdir(parents=True)

        with TemporaryDirectory(dir=TempDir) as TempDir:
            Ripper = Media.getRipper(Config, Path(TempDir))
            processDisc(
                Config,
                Device,
                Media,
                TempDir,
                Archiver,
                ArchiveTranscoder,
                Ripper,
                Transcoder,
                Tagger,
            )

        Coll.addDisc(Media)

    print('Device eject')
    Device.eject()


def startObserver(Observer: pyudev.MonitorObserver):
    Observer.start()

def joinObserver(Observer: pyudev.MonitorObserver):
    Observer.join()

def main():
    class ExitCode(Enum):
        DeviceNotReady = 1

    ParsedArgs = parseArgs(sys.argv[1:])

    LogLevel = ParsedArgs.msg_level
    NumericLogLevel = getattr(logging, LogLevel.upper())

    logging.basicConfig(level=NumericLogLevel)

    Config = config.readConfig()
    assert Config is not None

    if ParsedArgs.config:
        Config.reconfig()

    MBrainz = mb.MusicBrainz(Config)

    Coll = collection.Collection(Config, MBrainz)

    from dartt.optical import detectOpticalDrives
    OpticalDrives = detectOpticalDrives(Config)

    if not ParsedArgs.batch:
        from dartt.optical import detectOpticalDrives
        OpticalDrives = detectOpticalDrives(Config)

        for Drive in OpticalDrives:
            processDevice(Config, Drive, Coll, ParsedArgs)
        processCollection(Config, Coll)
        return

    def processUDevDevice(Device: pyudev.Device):
        logging.debug(f'Action: {Device.action}')
        logging.debug(f'Device: {Device.device_node} {Device.device_path} {Device.sys_path}')
        logging.debug(f'Device type: {Device.subsystem} {Device.device_type}')
        logging.debug(f'Properties: {list(Device.properties)}')
        logging.debug(f'Tags: {list(Device.tags)}')

        if Device.subsystem != 'block':
            logging.debug('Non-block device')
            return

        if Device.device_type != 'disk':
            logging.debug('Non-disk device')
            return

        if 'ID_CDROM' not in set(Device.properties):
            logging.debug('Not an optical drive')
            return

        if Device.action != 'change':
            logging.debug('Not a change event')
            return

        logging.debug(f'Changed device: {Device.sys_name}')

        Drive = optical.OpticalDrive(Device, Config)

        processDevice(Config, Drive, Coll, ParsedArgs)
        processCollection(Config, Coll)

        print('Waiting for drive', flush=True)

    Context = pyudev.Context()
    Monitor = pyudev.Monitor.from_netlink(Context)
    #Monitor.filter_by(subsystem='block', device_type='disk')
    Observer = pyudev.MonitorObserver(
        Monitor, callback=processUDevDevice, name='monitor-observer'
    )

    print('Waiting for drive', flush=True)

    #Observer.daemon = False
    startObserver(Observer)
    joinObserver(Observer)
