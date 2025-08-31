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
import discid
import getpass
#import gi
#gi.require_version('UDisks', '2.0')
#from gi.repository import UDisks, GLib
import logging
from pathlib import Path
import pyudev
from typing import Iterable
import xmltodict

import dartt.config as config
from dartt.device import Device, DeviceNotReadyError
from dartt.disc import Disc

class OpticalDrive(Device):
    def __init__(self, Dev: pyudev.Device, Config: config.Config):
        import dartt.musicbrainz as mb
        self._Device = Dev
        self._Musicbrainz = mb.MusicBrainz(Config)
        self._MountPoint = (
            Path('/media') / getpass.getuser()
        )
        if not self._MountPoint.exists():
            self._MountPoint.mkdir(parents=True)

    def __repr__(self) -> str:
        return f'{self._Device.sys_name}'

    def __str__(self) -> str:
        return self.__repr__()

    @property
    def id(self) -> str:
        return self._Device.sys_name

    @property
    def size(self) -> int:
        BlockSize = 512
        return self._Device.attributes.asint('size') * BlockSize

    @property
    def path(self) -> Path:
        return Path(self._Device.device_node)

    def mount(self) -> Path:
        import sh
        print(f'MountPoint: {self._MountPoint}')
        sh.udisksctl('mount', '-b', self._Device.device_node, '-o', 'ro', self._MountPoint)
        #sh.mount(self._Device.device_node, self._MountPoint)
        Children = [Child for Child in self._MountPoint.iterdir()]
        assert len(Children) == 1
        return self._MountPoint / Children[0]

        # ReadOnly = GLib.Variant('a{sv}', {'options': GLib.Variant('s', 'ro')})

        # Client = UDisks.Client.new_sync(None)
        # Manager = Client.get_object_manager()
        # for Obj in Manager.get_objects():
        #     Block = Obj.get_block()
        #     if not Block:
        #         continue
        #     DevicePath = Block.get_cached_property("Device").get_bytestring().decode('utf-8')
        #     print(f'DevicePath: {DevicePath} device_node: {self._Device.device_node}')
        #     if DevicePath == self._Device.device_node:
        #         print(f'MATCH')
        #         FS = Obj.get_filesystem()
        #         MountPoints = FS.call_mount_sync(ReadOnly, None)
        #         print((MountPoints))
        #         return MountPoints

    def umount(self):
        import sh
        sh.udisksctl('unmount', '-b', self._Device.device_node)
        # sh.umount(self._MountPoint)
        # NoOptions = GLib.Variant('a{sv}', {})

        # Client = UDisks.Client.new_sync(None)
        # Manager = Client.get_object_manager()
        # for Obj in Manager.get_objects():
        #     Block = Obj.get_block()
        #     if not Block:
        #         continue
        #     DevicePath = Block.get_cached_property("Device").get_bytestring().decode('utf-8')
        #     print(f'DevicePath: {DevicePath} device_node: {self._Device.device_node}')
        #     if DevicePath == self._Device.device_node:
        #         print(f'MATCH')
        #         FS = Obj.get_filesystem()
        #         FS.call_umount_sync(NoOptions, None)

    def open(self) -> Disc:
        if 'ID_CDROM_MEDIA_CD' in self._Device.keys():
            from dartt.audiocd import AudioCD
            DiscID = discid.read(self.path)
            logging.debug(f'DiscID read: {DiscID.id}')
            return AudioCD(DiscID, self._Musicbrainz)
        if 'ID_CDROM_MEDIA_DVD' in self._Device.keys():
            from dartt.dvd import DVD
            return DVD()
        if 'ID_CDROM_MEDIA_BD' in self._Device.keys():
            from dartt.bluray import BluRay
            MountPoint = self.mount()
            XMLDict = dict()
            MetaXML = MountPoint / 'BDMV' / 'META' / 'DL' / 'bdmt_eng.xml'
            if MetaXML.exists():
                with open(MetaXML, 'rb') as XML:
                    XMLDict = xmltodict.parse(XML)
            self.umount()

            return BluRay(XMLDict)

        raise DeviceNotReadyError(self.path)

    def eject(self):
        import sh
        eject = sh.Command('eject')
        eject(self.path)

def detectOpticalDrives(Config: config.Config) -> Iterable[OpticalDrive]:
    Context = pyudev.Context()
    Devices = Context.list_devices(subsystem='block', DEVTYPE='disk')

    return [OpticalDrive(Device, Config) for Device in Devices.match(ID_CDROM=1)
            if 'ID_CDROM' in Device.keys()]
