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

import discid
import getpass
from pathlib import Path
import pyfakefs
import pytest
import sh
from typing import Callable, Dict, Iterable, Sequence

import dartt.optical as optical
from dartt.audiocd import AudioCD
from dartt.dvd import DVD
from dartt.bluray import BluRay

from . import common

@pytest.mark.parametrize(
    'DeviceNames, DeviceNodes', [ ('sr0', '/dev/sr0'), ('sr1', '/dev/sr1'),
                                  [ ('sr0', '/dev/sr0'), ('sr3', '/dev/sr3') ] ]
)
def test_detectOpticalDrives(
        fs,
        monkeypatch,
        DefaultConfig,
        DeviceNames,
        DeviceNodes,
        PatchedPyUdevFactory,
        PatchedPassCommand,
):
    PatchedPyUdevFactory(DeviceNames, DeviceNodes, ['CD'])

    assert optical.detectOpticalDrives(DefaultConfig)

    for Device, Name in zip(
            optical.detectOpticalDrives(DefaultConfig), DeviceNames
    ):
        assert Device.id == Name


@pytest.mark.parametrize(
    'DiscType,ExpectedType', [
        ('CD', AudioCD), ('DVD', DVD), ('BD', BluRay)
    ]
)
def test_device_open(
        fs,
        monkeypatch,
        DefaultConfig,
        DiscType,
        ExpectedType,
        PatchedPyUdevFactory,
        PatchedDefaultDiscID,
        PatchedDefaultMusicBrainz,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    PatchedPyUdevFactory(['sr0'], ['/dev/sr0'], [DiscType])

    assert optical.detectOpticalDrives(DefaultConfig)

    for Device in optical.detectOpticalDrives(DefaultConfig):
        Disc = Device.open()
        assert isinstance(Disc, ExpectedType)


def test_device_open_failure(
        fs,
        monkeypatch,
        DefaultConfig,
        PatchedPyUdevFactory,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    PatchedUDisksCtlFactory(common.MockBDTree(), common.MockUDFTree())

    PatchedPyUdevFactory(['sr0', 'sr6'], ['/dev/sr0', '/dev/sr6'], ['', ''])
    assert optical.detectOpticalDrives(DefaultConfig)

    for Device in optical.detectOpticalDrives(DefaultConfig):
        with pytest.raises(RuntimeError):
            Disc = Device.open()


@pytest.mark.parametrize(
    'DiscType, MockFS, ExpectedPath', [
        (
            'BD',
            common.MockBDTree(),
            Path('/media') / getpass.getuser() / 'FAKE_BD'
        )
    ]
)
def test_device_mount(
        fs,
        DefaultConfig,
        DiscType,
        MockFS,
        ExpectedPath,
        DeviceFactory,
        PatchedPyUdevFactory,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    PatchedUDisksCtlFactory(MockFS, common.MockUDFTree())
    #PatchedPyUdevFactory(['sr0'], ['/dev/sr0'], DiscType)
    Device = DeviceFactory('sr0', '/dev/sr0', DiscType)
    Drive = optical.OpticalDrive(Device, DefaultConfig)

    MountPoint = Drive.mount()
    assert str(MountPoint) == str(ExpectedPath)
    assert MountPoint.exists()


@pytest.mark.parametrize(
    'DiscType, MockFS, ExpectedPath', [
        (
            'BD',
            common.MockBDTree(),
            Path('/media') / getpass.getuser() / 'FAKE_BD'
        )
    ]
)
def test_device_umount(
        fs,
        DefaultConfig,
        DiscType,
        MockFS,
        ExpectedPath,
        DeviceFactory,
        PatchedPyUdevFactory,
        PatchedUDisksCtlFactory,
        PatchedPassCommand,
):
    PatchedUDisksCtlFactory(MockFS, common.MockUDFTree())
    #PatchedPyUdevFactory(['sr0'], ['/dev/sr0'], DiscType)
    Device = DeviceFactory('sr0', '/dev/sr0', DiscType)
    Drive = optical.OpticalDrive(Device, DefaultConfig)

    MountPoint = Drive.mount()
    assert str(MountPoint) == str(ExpectedPath)
    assert MountPoint.exists()

    Drive.umount()

    assert not MountPoint.exists()
