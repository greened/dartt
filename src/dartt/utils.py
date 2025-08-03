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

"""
Utility functions for common tasks.
"""

from collections.abc import Mapping, Sequence
import shlex
import subprocess
from typing import Optional


def yesno(
        Msg: str,
        DefaultYes: Optional[bool] = None,
) -> bool:
    """Prompt the user with a yes/no question.

    :param Msg: The message to print (a ? will be appended)
    :returns: True if the answer is 'yes,' False otherwise

    """

    Default = ''
    if DefaultYes is not None:
        if DefaultYes:
            Default = ' [y]'
        else:
            Default = ' [n]'

    while True:
        Answer = input(f'{Msg}? (y/n){Default}: ').strip()
        if Answer.lower() in ["y","yes"]:
            return True
        elif Answer.lower() in ["n","no"]:
            return False
        elif Answer == '' and DefaultYes is not None:
            return DefaultYes

def query(
        Msg: str,
        Default: str = None
) -> str:
    """Ask the user for input, providing a default value.

    :param Msg: The query message
    :param Default: The default value
    :returns: The user's input

    """

    Message = (f'{Msg} [{Default}]' if Default is not None and len(Default) > 0
               else Msg)
    while True:
        Result = input(f'{Message}: ').strip() or Default
        if Result:
            return Result

def queryPositiveInt(
        Msg: str,
        Default: int
) -> int:
    """Ask the user for positive integer input, providing a default value.

    :param Msg: The query message
    :param Default: The default value
    :returns: The user's input

    """

    while True:
        Result = query(Msg, str(Default))
        if Result and Result.isdigit():
            return int(Result)
        print('Invalid input, must be a positive integer')

def menu(
        Msg: str,
        Choices: Sequence[str],
        Default: str = None
) -> tuple:
    """Show the user a menu of choices and prompt for input.

    :param Msg: The query message
    :param Choices: A sequence containing the choices
    :returns: The user's choice

    """

    Choices = { K:V for (K,V) in enumerate(Choices) }

    DefaultKey = None
    if Default is not None and len(Default) > 0:
        Keys = [ f'{K}' for K,V in Choices.items() if V == Default ]
        if (len(Keys) > 0):
            DefaultKey = Keys[0]

    while True:
        for (Key, Value) in Choices.items():
            print(f'[{Key}] {Value}')

        Choice = query(Msg, DefaultKey)
        try:
            Value = Choices[int(Choice)]
        except:
            print(f'Invalid choice "{Choice}"')
            continue
        return int(Choice), Value

def printOutputCallback(data: str):
    print(data, end='', flush=True)

def sanitizeFilename(name: str) -> str:
    translateTable = str.maketrans('/;', '%-')
    return name.translate(translateTable)


def captureCommand(command: str,
                   show_output=False,
                   show_error=True) -> str:
    """Run a command and capture its standard output.

    command: The command to run.

    show_output: Whether to display the command output as well as return it.

    show_error: Whether to show any standard error output.

    """
    cmd_args = shlex.split(command)

    proc = subprocess.Popen(cmd_args, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)

    # Wait for it to finish.
    out, err = proc.communicate()

    rc = proc.poll()

    if rc != 0:
        if show_error:
            print(err, end='', flush=True)
        raise Exception('{}: Process exited with code {}\nSTDOUT: {}\nSTDERR: {}'.format(command, rc, out, err))

    if show_output:
        print(out.decode(), end='', flush=True)

    return out.decode()
