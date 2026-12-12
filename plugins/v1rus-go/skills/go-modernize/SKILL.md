---
name: go-modernize
description: |-
  Modernize Go code with go fix after a go-line or toolchain bump, or to remove pre-1.22 idioms (loop-var copies, interface{}, sort.Slice, ioutil). Load when the go directive is raised or modernization is asked for. Never mixed into a bug fix or feature change.
---

Follow [reference/modernize.md](reference/modernize.md). Modernization is its own change, never bundled with behavior changes.
