# miri's advisories

Each file here is one advisory against miri-py, as an [OSV](https://ossf.github.io/osv-schema/) JSON record. There
are none yet.

The release workflow zips every `*.json` file in this folder into `osv-advisories.zip` and attaches it to the
release. `miri --describe` lists that file as miri's authoritative advisory source (`osv-local`).
`miri check-update` reads the copy on the latest release, so a user running an older version learns of an
advisory published after that version shipped. Public OSV has no records for miri, because miri is on no package index.

## Adding an advisory

Publish it with the fix release, as [SECURITY.md](../../SECURITY.md) sets out. Name the file after its id, such as
`MIRI-2026-0001.json`, and give the versions it affects as a `SEMVER` range:

```json
{
  "schema_version": "1.6.0",
  "id": "MIRI-2026-0001",
  "modified": "2026-12-22T00:00:00Z",
  "published": "2026-12-22T00:00:00Z",
  "summary": "One line on what an attacker gains",
  "affected": [
    {
      "package": {"name": "miri-py", "purl": "pkg:generic/miri-py"},
      "ranges": [
        {"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "0.14.1"}]}
      ]
    }
  ]
}
```

`check-update` reads `affected[].versions` and `SEMVER` or `ECOSYSTEM` ranges, and skips a record with a
`withdrawn` date. To withdraw an advisory, set `withdrawn` rather than deleting the file. A reader can then tell a
withdrawn advisory from one that never existed.
