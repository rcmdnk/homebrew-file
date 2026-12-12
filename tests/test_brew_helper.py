from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest

from . import brew_file as brew_file_module
from .brew_file import BrewFile, BrewHelper, CmdError, is_mac


@pytest.fixture
def helper() -> BrewHelper:
    bf = BrewFile()
    return bf.helper


def test_readstdout(helper: BrewHelper) -> None:
    proc = subprocess.Popen(
        ['printf', 'abc\n def \n\nghi'],
        stdout=subprocess.PIPE,
        stderr=None,
        text=True,
    )
    results = ['abc', ' def', 'ghi']
    for a, b in zip(helper.readstdout(proc), results):
        assert a == b


@pytest.mark.parametrize(
    ('cmd', 'ret', 'lines', 'exit_on_err', 'separate_err', 'env'),
    [
        ('echo test text', 0, ['test text'], True, False, None),
        (['echo', 'test', 'text'], 0, ['test text'], True, False, None),
        (
            'grep a no_such_file',
            2,
            ['grep: no_such_file: No such file or directory'],
            False,
            False,
            None,
        ),
        ('grep a no_such_file', 2, [], False, True, None),
        ('_wrong_command_ test', 2, None, False, False, None),
        (
            [f'{Path(__file__).parent}/scripts/proc_env_test.sh'],
            0,
            ['abc'],
            False,
            False,
            {'TEST_VAL': 'abc'},
        ),
    ],
)
def test_proc(
    helper: BrewHelper,
    cmd: str,
    ret: int,
    lines: list[str],
    exit_on_err: bool,
    separate_err: bool,
    env: dict | None,
) -> None:
    ret_proc, lines_proc = helper.proc(
        cmd,
        exit_on_err=exit_on_err,
        separate_err=separate_err,
        env=env,
    )
    assert ret_proc == ret
    if lines is not None:
        assert lines_proc == lines


@pytest.fixture
def err_cmd() -> dict[str, Any]:
    return {
        'ech test': {
            'ret': 2,
            'out': "[Errno 2] No such file or directory: 'ech'",
            'oserr': True,
        },
        'ls /path/to/not/exist': {
            'ret': 1 if is_mac() else 2,
            'out': (
                'ls: /path/to/not/exist: No such file or directory'
                if is_mac()
                else "ls: cannot access '/path/to/not/exist': No such file or directory"
            ),
            'oserr': False,
        },
    }


def test_proc_err(
    helper: BrewHelper,
    caplog: pytest.LogCaptureFixture,
    err_cmd: dict[str, Any],
    capfd: pytest.CaptureFixture,
) -> None:
    for cmd in err_cmd:
        caplog.clear()
        ret_proc, lines_proc = helper.proc(
            cmd,
            separate_err=False,
            exit_on_err=False,
        )
        assert ret_proc == err_cmd[cmd]['ret']
        assert lines_proc == [err_cmd[cmd]['out']]
        assert caplog.record_tuples == [
            ('tests.brew_file', logging.INFO, f'$ {cmd}'),
            (
                'tests.brew_file',
                logging.INFO,
                f'{err_cmd[cmd]["out"]}',
            ),
        ]
        out, err = capfd.readouterr()
        assert out == ''
        assert err == ''

    for cmd in err_cmd:
        caplog.clear()
        ret_proc, lines_proc = helper.proc(
            cmd,
            separate_err=True,
            exit_on_err=False,
        )
        assert ret_proc == err_cmd[cmd]['ret']
        assert lines_proc == []
        if err_cmd[cmd]['oserr']:
            record = [
                ('tests.brew_file', logging.INFO, f'$ {cmd}'),
                ('tests.brew_file', logging.ERROR, err_cmd[cmd]['out']),
            ]
            syserr = ''
        else:
            record = [('tests.brew_file', logging.INFO, f'$ {cmd}')]
            syserr = err_cmd[cmd]['out'] + '\n'
        assert caplog.record_tuples == record
        out, err = capfd.readouterr()
        assert out == ''
        assert err == syserr


def test_proc_err_exit_on_err(
    helper: BrewHelper,
    caplog: pytest.LogCaptureFixture,
    err_cmd: dict[str, Any],
    capfd: pytest.CaptureFixture,
) -> None:
    for cmd in err_cmd:
        caplog.clear()
        with pytest.raises(CmdError) as e:
            _ = helper.proc(
                cmd,
                separate_err=False,
                print_err=True,
                exit_on_err=True,
            )
        assert e.type == CmdError
        assert e.value.return_code == err_cmd[cmd]['ret']
        assert (
            str(e.value) == f'Failed at command: {cmd}\n{err_cmd[cmd]["out"]}'
        )
        assert caplog.record_tuples == [
            ('tests.brew_file', logging.INFO, f'$ {cmd}'),
            ('tests.brew_file', logging.INFO, err_cmd[cmd]['out']),
        ]
        out, err = capfd.readouterr()
        assert out == ''
        assert err == ''

    for cmd in err_cmd:
        caplog.clear()
        with pytest.raises(CmdError) as e:
            _ = helper.proc(
                cmd,
                separate_err=True,
                print_err=True,
                exit_on_err=True,
            )

        if err_cmd[cmd]['oserr']:
            record = [
                ('tests.brew_file', logging.INFO, f'$ {cmd}'),
                ('tests.brew_file', logging.ERROR, err_cmd[cmd]['out']),
            ]
            syserr = ''
        else:
            record = [('tests.brew_file', logging.INFO, f'$ {cmd}')]
            syserr = err_cmd[cmd]['out'] + '\n'
        assert e.type == CmdError
        assert e.value.return_code == err_cmd[cmd]['ret']
        assert str(e.value) == f'Failed at command: {cmd}\n'
        assert caplog.record_tuples == record
        out, err = capfd.readouterr()
        assert out == ''
        assert err == syserr


def test_proc_dryrun(helper: BrewHelper) -> None:
    ret_proc, lines_proc = helper.proc('echo test', dryrun=True)
    assert ret_proc == 0
    assert lines_proc == ['echo test']


def test_brew_val(helper: BrewHelper) -> None:
    prefix = Path(helper.proc('which brew')[1][0]).parents[1]
    assert helper.brew_val('prefix') == str(prefix)


def test_get_formula_list(helper: BrewHelper) -> None:
    assert isinstance(helper.get_formula_list(), list)


def test_get_cask_list(helper: BrewHelper) -> None:
    if not is_mac():
        pytest.skip('only for mac')
    assert isinstance(helper.get_cask_list(), list)


def test_flatten_dict(helper: BrewHelper) -> None:
    nested_dict = {'a': {'b': 1, 'c': {'d': 2}}, 'e': 3, 'f': {'g': 4}}
    flat_dict = helper.flatten_dict(nested_dict)
    assert flat_dict == {'b': 1, 'd': 2, 'e': 3, 'g': 4}


def test_name_and_token_key(helper: BrewHelper) -> None:
    # Test with full_name=False
    helper.opt['full_name'] = False
    assert helper.name_key() == 'name'
    assert helper.token_key() == 'token'

    # Test with full_name=True
    helper.opt['full_name'] = True
    assert helper.name_key() == 'full_name'
    assert helper.token_key() == 'full_token'


def test_get_json_info(helper: BrewHelper) -> None:
    # Test valid package
    info = helper.get_json_info('git', True)
    assert isinstance(info, dict)
    assert 'formulae' in info

    # Test invalid package
    info = helper.get_json_info('nonexistent-package', False)
    assert isinstance(info, list)
    assert any(
        'No available formula with the name "nonexistent-package".' in line
        for line in info
    )


def test_get_each_type_info(helper: BrewHelper) -> None:
    # Test formulae
    formula_info = helper.get_each_type_info('formulae')
    assert isinstance(formula_info, dict)
    assert len(formula_info) > 0

    if is_mac():
        # Test casks
        cask_info = helper.get_each_type_info('casks')
        assert isinstance(cask_info, dict)
        assert len(cask_info) > 0


def test_get_packages(helper: BrewHelper) -> None:
    # Test formulae
    formulae = helper.get_packages('formulae')
    assert isinstance(formulae, list)
    assert len(formulae) > 0

    # Test caching
    assert helper.get_packages('formulae') is formulae

    if is_mac():
        # Test casks
        casks = helper.get_packages('casks')
        assert isinstance(casks, list)
        assert len(casks) > 0


def test_get_all_info(helper: BrewHelper) -> None:
    info = helper.get_all_info()
    assert 'formulae' in info
    assert 'casks' in info

    # Test caching
    assert helper.get_all_info() is info


def test_get_all_info_non_mac(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Casks must not be evaluated on Linux, where get_each_type_info('casks')
    # can fail with Homebrew 6
    monkeypatch.setattr(brew_file_module, 'is_mac', lambda: False)
    monkeypatch.setattr(
        helper,
        'get_json_info',
        lambda *_args, **_kwargs: ['Error: failed'],
    )
    monkeypatch.setattr(
        helper,
        'get_each_type_info',
        lambda package_type: {package_type: {'name': package_type}},
    )
    info = helper.get_all_info()
    assert info == {
        'formulae': {'formulae': {'name': 'formulae'}},
        'casks': {},
    }


def test_get_desc_formula(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {'git': {'desc': 'Distributed revision control system'}},
        'casks': {},
    }
    assert (
        helper.get_desc('git', 'formulae')
        == 'Distributed revision control system'
    )


def test_get_desc_cask(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {},
        'casks': {'firefox': {'desc': 'Web browser'}},
    }
    assert helper.get_desc('firefox', 'casks') == 'Web browser'


def test_get_desc_missing(helper: BrewHelper) -> None:
    helper.info = {'formulae': {}, 'casks': {}}
    assert helper.get_desc('nonexistent-package-xyz', 'formulae') == ''


def test_get_desc_none_desc(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {'git': {'desc': None}},
        'casks': {},
    }
    assert helper.get_desc('git', 'formulae') == ''


def test_get_desc_no_desc_key(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {'git': {'name': 'git'}},
        'casks': {},
    }
    assert helper.get_desc('git', 'formulae') == ''


def test_get_installed_linked_keg(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {
            'pkg': {
                'linked_keg': '1.2.3',
                'installed': [
                    {'version': '1.2.2'},
                    {'version': '1.2.3'},
                ],
            },
        },
        'casks': {},
    }
    assert helper.get_installed('pkg') == {'version': '1.2.3'}


def test_get_installed_no_linked_keg(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {
            'pkg': {
                'linked_keg': None,
                'installed': [
                    {'version': '1.2.2'},
                    {'version': '1.2.3'},
                ],
            },
        },
        'casks': {},
    }
    assert helper.get_installed('pkg') == {'version': '1.2.3'}


def test_get_installed_reinstall_keg(helper: BrewHelper) -> None:
    helper.info = {
        'formulae': {
            'pkg': {
                'linked_keg': '1.2.3',
                'installed': [{'version': '1.2.3.reinstall'}],
            },
        },
        'casks': {},
    }
    assert helper.get_installed('pkg') == {'version': '1.2.3.reinstall'}


def test_get_installed_empty_installed(helper: BrewHelper) -> None:
    # Homebrew 6 can list a formula with an empty installed list.
    # https://github.com/rcmdnk/homebrew-file/issues/391
    helper.info = {
        'formulae': {'pkg': {'linked_keg': None, 'installed': []}},
        'casks': {},
    }
    assert helper.get_installed('pkg') == {}
    assert helper.get_option('pkg') == ''


def test_get_tap_packs(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    tap_info = [
        'Warning: some warning',
        '[',
        '{"name": "rcmdnk/file",',
        '"formula_names": ["rcmdnk/file/brew-file"],',
        '"cask_tokens": ["rcmdnk/file/dummy-cask"]}',
        ']',
    ]
    # brew tap-info can return non-zero even with valid JSON output
    monkeypatch.setattr(helper, 'proc', lambda **_kwargs: (1, tap_info))
    helper.opt['full_name'] = False
    packs = helper.get_tap_packs('rcmdnk/file')
    assert packs == {'formulae': ['brew-file'], 'casks': ['dummy-cask']}


def test_get_tap_packs_compact_json(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    tap_info = [
        '[{"name": "rcmdnk/file", "formula_names": [], "cask_tokens": []}]',
    ]
    monkeypatch.setattr(helper, 'proc', lambda **_kwargs: (0, tap_info))
    helper.opt['full_name'] = False
    packs = helper.get_tap_packs('rcmdnk/file')
    assert packs == {'formulae': [], 'casks': []}


def test_get_tap_packs_missing_tap(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    cmds: list[str] = []

    def proc(cmd: str, **_kwargs: object) -> tuple[int, list[str]]:
        cmds.append(cmd)
        if cmd.endswith('--installed'):
            return 0, [
                (
                    '[{"name": "rcmdnk/file", "formula_names": [],'
                    ' "cask_tokens": []}]'
                ),
            ]
        return 0, [
            (
                '[{"name": "homebrew/core", "installed": false,'
                ' "formula_names": ["homebrew/core/wget"],'
                ' "cask_tokens": []}]'
            ),
        ]

    monkeypatch.setattr(helper, 'proc', proc)
    helper.opt['full_name'] = False
    packs = helper.get_tap_packs('homebrew/core')
    assert packs == {'formulae': ['wget'], 'casks': []}
    assert cmds == [
        'brew tap-info --json --installed',
        'brew tap-info --json homebrew/core',
    ]
    helper.get_tap_packs('homebrew/core')
    assert len(cmds) == 2


def test_get_tap_packs_normalized_name(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    tap_info = [
        '[{"name": "rcmdnk/file", "formula_names": [], "cask_tokens": []}]',
    ]
    monkeypatch.setattr(helper, 'proc', lambda **_kwargs: (0, tap_info))
    packs = helper.get_tap_packs('Rcmdnk/homebrew-file')
    assert packs == {'formulae': [], 'casks': []}


def test_get_tap_packs_no_json(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    # https://github.com/rcmdnk/homebrew-file/issues/391
    monkeypatch.setattr(
        helper,
        'proc',
        lambda **_kwargs: (1, ['Error: Too many open files']),
    )
    with pytest.raises(RuntimeError) as e:
        helper.get_tap_packs('rcmdnk/file')
    assert 'brew tap-info' in str(e.value)
    assert 'Error: Too many open files' in str(e.value)


def test_get_tap_packs_broken_json(
    helper: BrewHelper, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        helper,
        'proc',
        lambda **_kwargs: (1, ['[', '{"name": "rcmdnk/file"']),
    )
    with pytest.raises(RuntimeError) as e:
        helper.get_tap_packs('rcmdnk/file')
    assert 'brew tap-info' in str(e.value)
