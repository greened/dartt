from contextlib import chdir
import getpass
import logging
from pathlib import Path
import pyudev
import shutil
import subprocess
import time
from typing import List, Optional, Tuple

import dartt.config as config
from dartt.disc import AudioDisc, AudioTrack
import dartt.utils as utils

class Mkudffs:
    def __init__(self, Config: config.Config, Command: str, TempDir: Path):
        self._Config = Config
        self._Mkudffs = Command
        self._TempDir = TempDir

    def createFrom(
            self,
            Dir: Path,
    ) -> Path:
        Usage = 0
        BlockSize = 512
        for Root, Dirs, Files in Dir.walk():
            for File in Files:
                Usage += (Root / File).stat().st_blocks * BlockSize

        print(f'Making UDF image with size {Usage}')

        UDFPath = self._TempDir / 'backup.udf'
        # Add 1% for metadata.
        UDFSize = Usage + int(0.01 * Usage)
        with open(UDFPath, 'w') as UDF:
            UDF.truncate(UDFSize)

        assert UDFPath.exists()
        assert UDFPath.is_file()

        Cmd = [
            self._Mkudffs,
            # '--media-type=bdr',
            '--udfrev=2.01',
            f'--blocksize={BlockSize}',
            '--mode=0777',
            str(UDFPath),
        ]
        subprocess.run(Cmd)

        import sh
        MountPoint = Path('/media') / getpass.getuser()

        sh.udisksctl(
            'loop-setup', '-f', UDFPath
        )

        LoopDevice = None

        # Find the created loop device.
        Context = pyudev.Context()

        UDFBlocks = UDFSize // BlockSize
        print(f'UDFBlocks: {UDFBlocks}')
        for Device in Context.list_devices(subsystem='block', DEVTYPE='disk'):
            print(f'Device: {Device.sys_name} Size: {Device.attributes.asint("size")} {type(Device.attributes.asint("size"))}')
            if (
                    Device.sys_name.startswith('loop')
                    and Device.attributes.asint('size') == UDFSize
            ):
                LoopDevice = Device.device_node
                break

        assert LoopDevice

        print(f"Created loop device {LoopDevice}")

        sh.udisksctl('mount', '-b', LoopDevice, '-o', 'rw', MountPoint)

        # Copy files to the image.
        for Item in Dir.iterdir():
            if Item.is_file():
                print(f'Copying {Item} -> {MountPoint}')
                shutil.copy2(Item, MountPoint)
            elif Item.is_dir():
                print(f'Copying -r {Item} -> {MountPoint} / {Item.name}')
                shutil.copytree(Item, MountPoint / Item.name)
            else:
                raise RuntimeError("Directory item is not a file or directory")

        sh.udisksctl('unmount', '-b', LoopDevice)

        sh.udisksctl('loop-delete', '-b', LoopDevice)

        return UDFPath
