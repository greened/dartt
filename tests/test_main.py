#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: 2023-present David A. Greene <dag@obbligato.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging
from pathlib import Path
import  tomllib
import pytest
import pyudev
import sys
from typing import Callable, Dict, Iterable, Sequence

import dartt.audiocd as audiocd
import dartt.collection as collection
import dartt.config as config
import dartt.disc as disc
from dartt.main import main
import dartt.musicbrainz as mb
import dartt.ripper as ripper
import dartt.transcoder as transcoder

def test_main_no_args(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
    MetaFlacCommandFactory: Callable,
):
    with monkeypatch.context() as M:
        # Find all tools.
        M.setattr('sh.which', lambda Tool: HomeDir / 'bin' / Tool)

        # Skip password prompt.
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        DiscID = DiscIDFactory()
        DiscIDDict = mb.discIDToDict(DiscID)
        MB = MBFactory()
        CDParanoiaCommand = CDParanoiaCommandFactory()
        FlacCommand = FlacCommandFactory()
        MetaFlacCommand = MetaFlacCommandFactory()
        Config = configFactory()

        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(['sr0'], ['/dev/sr0'], 'CD')
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('dartt.config.readConfig', lambda: Config)
        M.setattr('sys.argv', [ sys.argv[0] ])

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()

        Tags = {
            Path(): {}
        }
        def runCommand(Args):
            print(f'Command args: {Args}')
            TranscodePath = Path()
            if Args[0] == '/usr/bin/metaflac':
                if Args[1].startswith('--set-tag'):
                    TranscodePath = Path(Args[-1])
                    Tags[TranscodePath] = {}
            return (CDParanoiaCommand.run(CDTracks, Args)
                    if Args[0] == '/usr/bin/cdparanoia' else
                    FlacCommand.run(Args)
                    if Args[0] == '/usr/bin/flac' else
                    MetaFlacCommand.run(Args, Tags[TranscodePath])
                    if Args[0] == '/usr/bin/metaflac'
                    else commandFactory(Name, 'password'))

        M.setattr(
            'subprocess.run',
            lambda Args: runCommand(Args)
        )

        main()

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        RipPath = Path(Config.getAudioArchiveDir())

        # Convert mock DiscID to real DiscID.
        ExpectedDiscID = mb.getDiscIDFromDict(DiscIDDict)

        DiscIDPath = CD.getDiscIDPath(Config)
        assert DiscIDPath.exists()
        with open(DiscIDPath, 'rb') as InFile:
            ReadDiscIDDict = tomllib.load(InFile)

        ReadDiscID = mb.getDiscIDFromDict(ReadDiscIDDict)
        assert mb.isDiscIDEqual(ReadDiscID, ExpectedDiscID)

        Ripper = ripper.CDParanoiaRipper(Config)
        Transcoder = transcoder.FlacTranscoder(Config)

        ExpectedDiscInfo = CD.getDiscInfo()

        DiscInfoPath = CD.getDiscInfoPath(Config)
        assert DiscInfoPath.exists()
        with open(DiscInfoPath, 'rb') as InFile:
            ReadDiscInfoDict = tomllib.load(InFile)

        ReadDiscInfo = mb.getDiscInfoFromDict(Config, ReadDiscInfoDict)
        assert ReadDiscInfo == ExpectedDiscInfo

        for Track in AudioTracks:
            RippedPath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(RippedPath, Track)
            ExpectedInput = Ripper.getArchivedPath(Track)
            ExpectedOutput = Transcoder.getTranscodedPath(Track)
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()
            ExpectedTags = {
                'TITLE': f'{Track.Title}',
                'ALBUM': f'{Track.Disc.Title}',
                'TRACKNUMBER': f'{Track.Number}',
                'ARTIST': f'{Track.Artist}',
                'PERFORMER': f'{Track.Artist}',
            }
            assert Tags[TranscodedPath] == ExpectedTags

@pytest.mark.parametrize(
    'MsgLevel,Expected,Unexpected',
    [ ('debug', [ 'DEBUG', 'INFO', 'WARNING', 'ERROR' ], []),
      ('info', [ 'INFO', 'WARNING', 'ERROR' ], [ 'DEBUG' ]),
      ('warning', [ 'WARNING', 'ERROR' ], [ 'DEBUG', 'INFO' ]),
      ('error', [ 'ERROR' ], [ 'DEBUG', 'INFO', 'WARNING' ]) ]
)
def test_main_msg_level(
    monkeypatch,
    devicesFactory,
    configFactory,
    MBFactory: Callable,
    DiscIDFactory: Callable,
    caplog,
    MsgLevel,
    Expected,
    Unexpected
):
    with monkeypatch.context() as M:
        Config = configFactory()
        DiscID = DiscIDFactory()
        MB = MBFactory()

        # Skip password prompt.
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        # Make main set the caplog level.
        M.setattr(
            'logging.basicConfig',
            lambda **kwargs: caplog.set_level(getattr(
                logging,
                MsgLevel.upper()
            ))
        )

        # Generate some output
        def genOutput():
            logging.debug('debug')
            logging.info('info')
            logging.warning('warning')
            logging.error('error')
            return Config

        M.setattr('dartt.config.readConfig', genOutput)

        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(['sr0'], ['/dev/sr0'], 'CD')
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )

        # Set the message level.
        M.setattr('sys.argv', [ sys.argv[0], '--msg-level', MsgLevel ])

        main()

    for Text in Expected:
        assert Text in caplog.text

    for Text in Unexpected:
        assert Text not in caplog.text

def test_main_no_disc(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
):
    with monkeypatch.context() as M:
        # Find all tools.
        M.setattr('sh.which', lambda Tool: HomeDir / 'bin' / Tool)

        # Skip password prompt.
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        DiscID = DiscIDFactory()
        MB = MBFactory()
        CDParanoiaCommand = CDParanoiaCommandFactory()
        FlacCommand = FlacCommandFactory()
        Config = configFactory()

        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(['sr0'], ['/dev/sr0'], '')
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr('discid.read', lambda Device: DiscID)
        M.setattr('dartt.config.readConfig', lambda: Config)
        M.setattr('sys.argv', [ sys.argv[0] ])

        main()


@pytest.mark.skip
def test_main_monitor(
    tmp_path,
    monkeypatch,
    configFactory,
    MBFactory: Callable,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    commandFactory: Callable,
    CDParanoiaCommandFactory: Callable,
    FlacCommandFactory: Callable,
):
    with monkeypatch.context() as M:
        # Find all tools.
        M.setattr('sh.which', lambda Tool: HomeDir / 'bin' / Tool)

        # Skip password prompt.
        M.setattr(
            'sh.Command',
            lambda name: lambda *args: '' if name == 'eject' else 'password'
        )

        DiscID = DiscIDFactory()
        MB = MBFactory()
        CDParanoiaCommand = CDParanoiaCommandFactory()
        FlacCommand = FlacCommandFactory()
        Config = configFactory()

        Observer = None
        def startObserver(Observe: pyudev.MonitorObserver):
            print('Start observer')
            Observer = Observe
            M.setattr(
                Observer.monitor, 'poll',
                lambda timeout: devicesFactory(['sr0'], ['/dev/sr0'], 'CD')
            )
            Observer.start()

        def joinObserver(Observe: pyudev.MonitorObserver):
            # Trigger a disc event.
            Observe.join(10)

        def stopObserver():
            Observer.stop()

        def processCollection(
            Config: config.Config,
            Coll: collection.Collection,
        ):
            print('Process collection')
            for Disc in Coll.getAudioDiscs():
                Disc.transcode(Config)
            stopObserver()

        M.setattr(
            'dartt.main.startObserver',
            lambda Obs: startObserver(Obs)
        )
        M.setattr(
            'dartt.main.joinObserver',
            lambda Obs: joinObserver(Obs)
        )
        M.setattr(
            'dartt.main.processCollection',
            lambda Config, Coll: processCollection(Config, Coll)
        )
        M.setattr(
            'musicbrainzngs.get_releases_by_discid',
            lambda *args, **kwargs: MB.info
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('dartt.config.readConfig', lambda: Config)
        M.setattr(
            'sys.argv', [ sys.argv[0], '--monitor', '--msg-level', 'debug' ]
        )

        main()

        MBrainz = mb.MusicBrainz(Config)
        CD = audiocd.AudioCD(DiscID, MBrainz)
        CDTracks =  CD.getTrackInfo()

        M.setattr(
            'subprocess.run',
            lambda Args: (CDParanoiaCommand.run(CDTracks, Args)
                          if Args[0] == '/usr/bin/cdparanoia' else
                          FlacCommand.run(Args)
                          if Args[0] == '/usr/bin/flac'
                          else commandFactory(Name, 'password')))

        AudioTracks = map(lambda CDTrack: disc.AudioTrack(CDTrack), CDTracks)

        RipPath = Path(Config.getAudioArchiveDir())
        DiscIDPath = CD.getDiscIDPath(Config)
        assert DiscIDPath.exists()

        Ripper = ripper.CDParanoiaRipper(Config)
        Transcoder = transcoder.FlacTranscoder(Config)

        for Track in AudioTracks:
            RippedPath = Ripper.getArchivedPath(Track)
            TranscodedPath = Transcoder.transcode(RippedPath, Track)
            ExpectedInput = Ripper.getArchivedPath(Track)
            ExpectedOutput = Transcoder.getTranscodedPath(Track)
            assert ExpectedInput.exists()
            assert ExpectedOutput.exists()

def test_main_id(
    tmp_path,
    monkeypatch,
    configFactory,
    devicesFactory: Callable,
    DiscIDFactory: Callable,
    capsys,
):
    with monkeypatch.context() as M:
        # Find all tools.
        M.setattr('sh.which', lambda Tool: HomeDir / 'bin' / Tool)

        # Skip password prompt.
        M.setattr('sh.Command', lambda name: lambda *args: 'password')

        DiscID = DiscIDFactory()
        Config = configFactory()

        M.setattr(
            'pyudev.Context.list_devices',
            lambda s, **kwargs: devicesFactory(['sr0'], ['/dev/sr0'], 'CD')
        )
        M.setattr(
            'discid.read', lambda Device: DiscID
        )
        M.setattr('dartt.config.readConfig', lambda: Config)
        M.setattr('sys.argv', [ sys.argv[0], '--id' ])

        main()

        Captured = capsys.readouterr()

        assert DiscID.id in Captured.out
