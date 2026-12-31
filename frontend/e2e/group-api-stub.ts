import { Page, Route } from '@playwright/test';
import { ANNA, StubAccount, problem } from './helpers';
import { GroupRef, O_RING_TEAM } from './setup-api-stub';

/** An in-memory stand-in for the groups API (spec 011 contracts/rest-api.md). */
export const PEOPLE = ['Anna', 'Bert', 'Clara', 'Emil'].map((name, i) => ({
  id: `3f0c1b0e-0000-4000-8000-00000000000${i + 1}`,
  display_name: `${name} Example`,
  /** Emil is deactivated: still a member, but not offered as a new one. */
  active: name !== 'Emil',
}));
const NOT_MANAGER = 'Only a manager of this group can change it.';
const LAST_MANAGER = 'Name another manager first, or delete the group.';

interface Group extends GroupRef {
  members: { name: string; manager: boolean }[];
}

export function oRingTeam(): Group {
  return {
    ...O_RING_TEAM,
    members: [
      { name: 'Anna Example', manager: true },
      { name: 'Bert Example', manager: false },
      { name: 'Emil Example', manager: false },
    ],
  };
}

export async function stubGroupApi(
  page: Page,
  groups: Group[] = [],
  viewer: StubAccount = ANNA,
): Promise<void> {
  const own = (group: Group) => group.members.find((m) => m.name === viewer.display_name);
  const summary = (group: Group) => ({
    id: group.id,
    name: group.name,
    member_count: group.members.length,
    i_am_member: !!own(group),
    i_am_manager: own(group)?.manager === true,
  });
  const person = (name: string) => PEOPLE.find((p) => p.display_name === name) ?? PEOPLE[0];
  const detail = (group: Group) => ({
    ...summary(group),
    members: group.members.map(({ name, manager }) => ({
      account_id: person(name).id,
      display_name: name,
      me: name === viewer.display_name,
      manager,
      active: person(name).active,
    })),
  });
  const groupOf = (route: Route) => {
    const id = /\/groups\/([^/?]+)/.exec(route.request().url())?.[1];
    return groups.find((group) => group.id === id);
  };

  await page.route('**/api/v1/accounts', (route) =>
    route.fulfill({
      json: PEOPLE.filter((p) => p.active).map(({ id, display_name }) => ({ id, display_name })),
    }),
  );

  await page.route('**/api/v1/groups', (route) => {
    if (route.request().method() === 'POST') {
      const name = String(route.request().postDataJSON().name).trim();
      if (groups.some((group) => group.name.toLowerCase() === name.toLowerCase())) {
        const detail = `A group named “${name}” already exists.`;
        return route.fulfill(problem(409, 'Conflict', detail));
      }
      const group: Group = {
        id: `99999999-0000-4000-8000-00000000010${groups.length}`,
        name,
        members: [{ name: viewer.display_name, manager: true }],
      };
      groups.push(group);
      return route.fulfill({ status: 201, json: detail(group) });
    }
    const mineFirst = [...groups].sort((a, b) => Number(!!own(b)) - Number(!!own(a)));
    return route.fulfill({ json: mineFirst.map(summary) });
  });

  await page.route('**/api/v1/groups/*', (route) => {
    const group = groupOf(route);
    if (!group) {
      return route.fulfill(problem(404, 'Not Found', 'The group does not exist.'));
    }
    const method = route.request().method();
    if (method !== 'GET' && !own(group)?.manager) {
      return route.fulfill(problem(403, 'Forbidden', NOT_MANAGER));
    }
    if (method === 'DELETE') {
      groups.splice(groups.indexOf(group), 1);
      return route.fulfill({ status: 204 });
    }
    if (method === 'PATCH') {
      group.name = String(route.request().postDataJSON().name).trim();
    }
    return route.fulfill({ json: detail(group) });
  });

  await page.route('**/api/v1/groups/*/members/*', (route) => {
    const group = groupOf(route);
    const id = /\/members\/([^/?]+)/.exec(route.request().url())?.[1];
    const name = PEOPLE.find((p) => p.id === id)?.display_name;
    if (!group || !name) {
      return route.fulfill(problem(404, 'Not Found', 'The group does not exist.'));
    }
    const method = route.request().method();
    const leaving = method === 'DELETE' && name === viewer.display_name;
    if (!own(group)?.manager && !leaving) {
      return route.fulfill(problem(403, 'Forbidden', NOT_MANAGER));
    }
    const member = group.members.find((m) => m.name === name);
    const manager = method === 'PATCH' && route.request().postDataJSON().manager === true;
    const others = group.members.some((m) => m.manager && m.name !== name);
    if (method !== 'PUT' && !manager && member?.manager && !others) {
      return route.fulfill(problem(409, 'Conflict', LAST_MANAGER));
    }
    if (method === 'DELETE') {
      group.members = group.members.filter((m) => m.name !== name);
      return route.fulfill({ status: 204 });
    }
    if (member && method === 'PATCH') {
      member.manager = manager;
    } else if (!member) {
      group.members.push({ name, manager: false });
    }
    return route.fulfill({ json: detail(group) });
  });
}
