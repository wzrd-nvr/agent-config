// <SKILL_DIR>/scripts/migrate-once.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { migrate } from './migrate-once.mjs';
import { lint } from './lint.mjs';

function tmpVault() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  fs.mkdirSync(path.join(dir, 'global'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'branches'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'archive'), { recursive: true });
  // feedback note, linked to by an old prefixed slug
  fs.writeFileSync(path.join(dir, 'feedback_terse_comments.md'),
    '---\nname: terse-comments\ndescription: keep comments terse\nmetadata:\n  type: feedback\n---\nrelated [[terse-comments]]');
  // project note that states a branch in the body
  fs.writeFileSync(path.join(dir, 'project_widget.md'),
    '---\nname: widget\ndescription: the widget work\nmetadata:\n  type: project\n---\nOn branch `feat-widget` we did stuff. see [[terse-comments]]');
  // orphan + duplicate
  fs.writeFileSync(path.join(dir, 'deploy-build-pipeline.md'), '# pipeline notes');
  fs.writeFileSync(path.join(dir, 'feedback_no_coauthor.md'), 'old dup');
  fs.writeFileSync(path.join(dir, 'MEMORY.md'), '# old index');
  return dir;
}

test('migrate sorts, renames, and yields a clean lint', () => {
  const dir = tmpVault();
  const { unresolved } = migrate(dir);
  assert.deepEqual(unresolved, []);
  assert.ok(fs.existsSync(path.join(dir, 'global', 'terse-comments.md')));
  assert.ok(fs.existsSync(path.join(dir, 'branches', 'feat-widget', 'widget.md')));
  assert.ok(fs.existsSync(path.join(dir, 'archive', 'deploy-build-pipeline.md')));
  assert.ok(!fs.existsSync(path.join(dir, 'feedback_no_coauthor.md')));
  assert.deepEqual(lint(dir), []); // full integrity after migration
});
