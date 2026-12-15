"""The planner over an in-memory directory: what is missing, what differs, and convergence.

No DC and no Samba. `apply_to_model` mirrors what directory.Applier does to a DC, so the
tests can run the plan, apply it, and check that a second plan is empty.
"""

from __future__ import annotations

import unittest
from dataclasses import replace
from typing import Any

from samba_nix.config import Config, parse_config
from samba_nix.model import (
    UF_ACCOUNTDISABLE,
    UF_NORMAL_ACCOUNT,
    Change,
    Directory,
    LiveGroup,
    LiveUser,
    norm_dn,
)
from samba_nix.plan import plan

BASE = "DC=ad,DC=example,DC=com"
OU = "OU=Staff,DC=ad,DC=example,DC=com"

# Change attribute name (as in the record) to the LiveUser field it writes.
USER_FIELDS = {
    "displayName": "display_name",
    "gecos": "gecos",
    "gidNumber": "gid_number",
    "loginShell": "login_shell",
    "mail": "mail",
    "uidNumber": "uid_number",
    "unixHomeDirectory": "unix_home",
}


def declaration() -> dict[str, Any]:
    return {
        "schema": 1,
        "baseDn": BASE,
        "usersOu": OU,
        "groups": [
            {
                "name": "admins",
                "description": "Full sudo",
                "gidNumber": 10001,
                "members": ["alice"],
            },
            {
                "name": "staff",
                "description": "All staff",
                "gidNumber": 10002,
                "members": ["alice", "bob"],
            },
        ],
        "users": [
            {
                "name": "alice",
                "displayName": "Alice Example",
                "mail": "alice@example.com",
                "uidNumber": 10001,
                "gidNumber": 10002,
                "loginShell": "/bin/bash",
                "unixHome": "/home/alice",
                "groups": ["admins", "staff"],
                "disabled": False,
            },
            {
                "name": "bob",
                "displayName": "Bob Example",
                "mail": "bob@example.com",
                "uidNumber": 10003,
                "gidNumber": 10002,
                "loginShell": "/bin/bash",
                "unixHome": "/home/bob",
                "groups": ["staff"],
                "disabled": False,
            },
            {
                "name": "carol",
                "displayName": "Carol Example",
                "mail": "carol@example.com",
                "uidNumber": 10004,
                "gidNumber": 10002,
                "loginShell": "/bin/bash",
                "unixHome": "/home/carol",
                "groups": [],
                "disabled": True,
            },
        ],
    }


def config() -> Config:
    return parse_config(declaration())


def user_dn(directory: Directory, cfg: Config, login: str) -> str:
    user = directory.users.get(login)
    return user.dn if user is not None else cfg.user_dn(login)


def apply_to_model(directory: Directory, cfg: Config, change: Change) -> None:
    """Make `change` in the in-memory directory, the way directory.Applier does on a DC."""
    new: Any = change.new
    if change.action == "create":
        if change.kind == "ou":
            directory.ous = directory.ous | {norm_dn(change.dn)}
        elif change.kind == "user":
            uac = UF_NORMAL_ACCOUNT | (UF_ACCOUNTDISABLE if new["disabled"] else 0)
            directory.users[change.name] = LiveUser(
                name=change.name,
                dn=change.dn,
                user_account_control=uac,
                display_name=new["displayName"],
                gecos=new["gecos"],
                mail=new["mail"],
                uid_number=new["uidNumber"],
                gid_number=new["gidNumber"],
                login_shell=new["loginShell"],
                unix_home=new["unixHomeDirectory"],
            )
        elif change.kind == "group":
            directory.groups[change.name] = LiveGroup(
                name=change.name,
                dn=change.dn,
                description=new["description"],
                gid_number=new["gidNumber"],
            )
    elif change.action == "set":
        if change.kind == "user":
            user = directory.users[change.name]
            if change.attribute == "disabled":
                uac = user.user_account_control
                uac = uac | UF_ACCOUNTDISABLE if new else uac & ~UF_ACCOUNTDISABLE
                directory.users[change.name] = replace(user, user_account_control=uac)
            else:
                field = USER_FIELDS[str(change.attribute)]
                directory.users[change.name] = replace(user, **{field: new})
        else:
            group = directory.groups[change.name]
            if change.attribute == "memberUid":
                directory.groups[change.name] = replace(
                    group, member_uids=tuple(sorted(new))
                )
            elif change.attribute == "description":
                directory.groups[change.name] = replace(group, description=new)
            elif change.attribute == "gidNumber":
                directory.groups[change.name] = replace(group, gid_number=new)
    elif change.action == "add":
        group = directory.groups[change.name]
        added = frozenset(norm_dn(user_dn(directory, cfg, login)) for login in new)
        directory.groups[change.name] = replace(
            group, member_dns=group.member_dns | added
        )


def converge(directory: Directory, cfg: Config) -> list[Change]:
    """Plan, apply every change in order, and return what was applied."""
    changes = plan(cfg, directory)
    for change in changes:
        apply_to_model(directory, cfg, change)
    return changes


def shape(changes: list[Change]) -> list[tuple[str, str, str, str | None]]:
    return [(c.action, c.kind, c.name, c.attribute) for c in changes]


class NormDnTest(unittest.TestCase):
    def test_case_and_spacing_around_commas_do_not_matter(self) -> None:
        self.assertEqual(
            norm_dn("CN=Alice, OU=Staff ,DC=ad"), "cn=alice,ou=staff,dc=ad"
        )


class EmptyDirectoryTest(unittest.TestCase):
    def test_plans_the_ou_groups_users_then_members_in_order(self) -> None:
        changes = plan(config(), Directory())
        self.assertEqual(
            shape(changes),
            [
                ("create", "ou", OU, None),
                ("create", "group", "admins", None),
                ("create", "group", "staff", None),
                ("create", "user", "alice", None),
                ("create", "user", "bob", None),
                ("create", "user", "carol", None),
                ("add", "group", "admins", "member"),
                ("set", "group", "admins", "memberUid"),
                ("add", "group", "staff", "member"),
                ("set", "group", "staff", "memberUid"),
            ],
        )

    def test_a_create_carries_every_attribute_and_no_password(self) -> None:
        alice = next(
            c
            for c in plan(config(), Directory())
            if c.kind == "user" and c.name == "alice"
        )
        self.assertEqual(alice.dn, f"CN=alice,{OU}")
        self.assertEqual(
            alice.new,
            {
                "disabled": False,
                "displayName": "Alice Example",
                "gecos": "Alice Example",
                "gidNumber": 10002,
                "loginShell": "/bin/bash",
                "mail": "alice@example.com",
                "uidNumber": 10001,
                "unixHomeDirectory": "/home/alice",
            },
        )

    def test_the_disabled_user_is_created_disabled(self) -> None:
        carol = next(
            c
            for c in plan(config(), Directory())
            if c.kind == "user" and c.name == "carol"
        )
        new = carol.new
        assert isinstance(new, dict)
        self.assertIs(new["disabled"], True)

    def test_group_creates_use_the_group_container(self) -> None:
        staff = next(
            c
            for c in plan(config(), Directory())
            if c.kind == "group" and c.name == "staff"
        )
        self.assertEqual(staff.dn, f"CN=staff,CN=Users,{BASE}")
        self.assertEqual(staff.new, {"description": "All staff", "gidNumber": 10002})

    def test_membership_lists_are_sorted_logins(self) -> None:
        changes = plan(config(), Directory())
        staff_add = next(c for c in changes if c.action == "add" and c.name == "staff")
        self.assertEqual(staff_add.new, ["alice", "bob"])
        staff_uid = next(
            c for c in changes if c.attribute == "memberUid" and c.name == "staff"
        )
        self.assertEqual(staff_uid.new, ["alice", "bob"])
        self.assertEqual(staff_uid.old, [])

    def test_a_member_is_added_only_after_its_group_is_created(self) -> None:
        changes = plan(config(), Directory())
        last_group_create = max(
            i
            for i, c in enumerate(changes)
            if c.action == "create" and c.kind == "group"
        )
        first_member_change = min(i for i, c in enumerate(changes) if c.action == "add")
        self.assertLess(last_group_create, first_member_change)


class ConvergenceTest(unittest.TestCase):
    def test_a_second_plan_after_applying_is_empty(self) -> None:
        cfg = config()
        live = Directory()
        self.assertTrue(converge(live, cfg))
        self.assertEqual(plan(cfg, live), [])

    def test_running_twice_writes_nothing_the_second_time(self) -> None:
        cfg = config()
        live = Directory()
        converge(live, cfg)
        self.assertEqual(converge(live, cfg), [])


class DriftTest(unittest.TestCase):
    def converged(self) -> tuple[Config, Directory]:
        cfg = config()
        live = Directory()
        converge(live, cfg)
        return cfg, live

    def test_only_the_differing_attribute_is_written(self) -> None:
        cfg, live = self.converged()
        live.users["alice"] = replace(live.users["alice"], mail="old@example.com")
        changes = plan(cfg, live)
        self.assertEqual(len(changes), 1)
        change = changes[0]
        self.assertEqual(
            (change.action, change.kind, change.name), ("set", "user", "alice")
        )
        self.assertEqual(
            (change.attribute, change.old, change.new),
            ("mail", "old@example.com", "alice@example.com"),
        )
        self.assertEqual(change.dn, f"CN=alice,{OU}")

    def test_a_declared_disabled_user_that_is_enabled_is_disabled(self) -> None:
        cfg, live = self.converged()
        live.users["carol"] = replace(
            live.users["carol"], user_account_control=UF_NORMAL_ACCOUNT
        )
        changes = plan(cfg, live)
        self.assertEqual(shape(changes), [("set", "user", "carol", "disabled")])
        self.assertIs(changes[0].new, True)

    def test_a_declared_enabled_user_that_is_disabled_is_enabled(self) -> None:
        cfg, live = self.converged()
        live.users["alice"] = replace(
            live.users["alice"],
            user_account_control=UF_NORMAL_ACCOUNT | UF_ACCOUNTDISABLE,
        )
        changes = plan(cfg, live)
        self.assertEqual(shape(changes), [("set", "user", "alice", "disabled")])
        self.assertIs(changes[0].new, False)

    def test_a_group_with_the_wrong_description_and_gid(self) -> None:
        cfg, live = self.converged()
        live.groups["staff"] = replace(
            live.groups["staff"], description="old", gid_number=9999
        )
        changes = plan(cfg, live)
        self.assertEqual(
            shape(changes),
            [
                ("set", "group", "staff", "description"),
                ("set", "group", "staff", "gidNumber"),
            ],
        )

    def test_a_user_in_another_container_is_modified_not_moved(self) -> None:
        cfg, live = self.converged()
        elsewhere = f"CN=alice,OU=Old,{BASE}"
        live.users["alice"] = replace(
            live.users["alice"], dn=elsewhere, mail="x@example.com"
        )
        # AD rewrites the group's member value when an object moves, so the groups follow.
        for name in ("admins", "staff"):
            group = live.groups[name]
            moved = frozenset(
                norm_dn(elsewhere) if dn == norm_dn(f"CN=alice,{OU}") else dn
                for dn in group.member_dns
            )
            live.groups[name] = replace(group, member_dns=moved)
        changes = plan(cfg, live)
        self.assertEqual(shape(changes), [("set", "user", "alice", "mail")])
        self.assertEqual(changes[0].dn, elsewhere)

    def test_a_missing_ou_is_created_and_an_existing_one_is_not(self) -> None:
        cfg, live = self.converged()
        self.assertEqual(plan(cfg, live), [])
        live.ous = frozenset()
        self.assertEqual(shape(plan(cfg, live)), [("create", "ou", OU, None)])


class MembershipTest(unittest.TestCase):
    def converged(self) -> tuple[Config, Directory]:
        cfg = config()
        live = Directory()
        converge(live, cfg)
        return cfg, live

    def test_membership_is_add_only(self) -> None:
        cfg, live = self.converged()
        dave_dn = f"CN=dave,{OU}"
        live.users["dave"] = LiveUser(name="dave", dn=dave_dn)
        staff = live.groups["staff"]
        live.groups["staff"] = replace(
            staff,
            member_dns=staff.member_dns | {norm_dn(dave_dn)},
            member_uids=("alice", "bob", "dave"),
        )
        # dave is not in the declaration, and he is kept: nothing is removed or re-added.
        self.assertEqual(plan(cfg, live), [])

    def test_memberuid_names_a_kept_member_the_declaration_does_not(self) -> None:
        cfg, live = self.converged()
        dave_dn = f"CN=dave,{OU}"
        live.users["dave"] = LiveUser(name="dave", dn=dave_dn)
        staff = live.groups["staff"]
        live.groups["staff"] = replace(
            staff, member_dns=staff.member_dns | {norm_dn(dave_dn)}
        )
        changes = plan(cfg, live)
        self.assertEqual(shape(changes), [("set", "group", "staff", "memberUid")])
        self.assertEqual(changes[0].new, ["alice", "bob", "dave"])

    def test_memberuid_drops_a_login_that_is_not_a_member(self) -> None:
        cfg, live = self.converged()
        admins = live.groups["admins"]
        live.groups["admins"] = replace(admins, member_uids=("alice", "eve"))
        changes = plan(cfg, live)
        self.assertEqual(shape(changes), [("set", "group", "admins", "memberUid")])
        self.assertEqual(changes[0].new, ["alice"])
        self.assertEqual(changes[0].old, ["alice", "eve"])

    def test_a_member_is_recognised_at_its_real_dn(self) -> None:
        cfg, live = self.converged()
        elsewhere = f"CN=bob,OU=Old,{BASE}"
        live.users["bob"] = replace(live.users["bob"], dn=elsewhere)
        staff = live.groups["staff"]
        live.groups["staff"] = replace(
            staff, member_dns=frozenset({norm_dn(elsewhere)}), member_uids=("bob",)
        )
        changes = plan(cfg, live)
        add = next(c for c in changes if c.action == "add")
        # bob is already a member at his real DN, so only alice is missing.
        self.assertEqual(add.new, ["alice"])
        self.assertEqual(add.dn, live.groups["staff"].dn)

    def test_a_group_missing_from_the_directory_is_planned_with_its_members(
        self,
    ) -> None:
        cfg, live = self.converged()
        del live.groups["admins"]
        changes = plan(cfg, live)
        self.assertEqual(
            shape(changes),
            [
                ("create", "group", "admins", None),
                ("add", "group", "admins", "member"),
                ("set", "group", "admins", "memberUid"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
