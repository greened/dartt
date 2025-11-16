from contextlib import chdir
import logging
from pathlib import Path
import subprocess
import time
from typing import List, Optional, Tuple

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack
import dartt.utils as utils

class CDParanoia:
    def __init__(
            self, Config: config.Config, CDParanoia: str, TempDir: Path
    ):
        self._Config = Config
        self._CDParanoia = CDParanoia
        self._ExtraArgs = Config.getAudioRipperArgs()
        self._Delay = Config.getAudioRipperDelay()
        self._TempDir = TempDir

    def getRippedPath(self, Track: AudioTrack):
        RippedPath = self._TempDir / f'track{Track.Number:>02}.cdda.wav'
        if '-f' in self._ExtraArgs:
            RippedPath = RippedPath.with_suffix('.aiff')
        return RippedPath

    def getRippedDiscPath(self, Disc: AudioDisc):
        RippedPath = self._TempDir / 'rip.wav'
        if '-f' in self._ExtraArgs:
            RippedPath = RippedPath.with_suffix('.aiff')
        return RippedPath

    def rip(
            self,
            Disc: AudioDisc,
            TracksToRip: List[AudioTrack],
    ) -> List[Tuple[AudioTrack, Path]]:
        logging.debug(
            f'Ripping disc: {Disc}'
        )
        logging.debug(
            f'Ripping tracks: {TracksToRip}'
        )

        with chdir(self._TempDir):
            print(f'Ripping audio disc "{Disc.getTitle()}"')
            if Disc.hasNum():
                print(f'Disc {Disc.getNum()}')

            RipAll = len(TracksToRip) == len(Disc.getTrackInfo())
            if RipAll:
                print('Ripping all tracks')

            if RipAll and self._Delay == 0:
                Cmd = [self._CDParanoia]
                Cmd += self._ExtraArgs
                Cmd.append('--batch')
                subprocess.run(Cmd)
            else:
                for Track in TracksToRip:
                    time.sleep(self._Delay)
                    print(
                        f'Ripping {Track.Number:>02}: {Track.Title}'
                    )
                    RippedPath = self.getRippedPath(Track)
                    Cmd = [self._CDParanoia]
                    Cmd += self._ExtraArgs
                    Cmd += [ str(Track.Number), str(RippedPath) ]
                    subprocess.run(Cmd)


        Tracks = []
        logging.debug(
            f'Processing tracks: {Disc.getTrackInfo()}'
        )
        for Track in TracksToRip:
            # TODO: Make this configurable.
            RippedPath = self.getRippedPath(Track)
            logging.debug(
                f'RippedPath: {RippedPath} Exists: {RippedPath.exists()}'
            )

            if RippedPath.exists():
                Tracks.append((Track, RippedPath))

        return Tracks

    def ripDisc(
            self,
            Disc: AudioDisc,
    ) -> Path:
        print(f'Archiving audio disc "{Disc.getTitle()}"')
        if Disc.hasNum():
            print(f'Disc {Disc.getNum()} {Disc.getNumTitle()}')

        RippedPath = self.getRippedDiscPath(Disc)
        Cmd = [self._CDParanoia, '1-']
        Cmd.extend([str(RippedPath)])
        subprocess.run(Cmd)

        assert RippedPath.exists()
        return RippedPath
