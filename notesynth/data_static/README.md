# world_universities.json

Universities of the world and their email domains, used to put a new student into their university's group
automatically when they sign up with a university email address NoteSynth doesn't know yet
(`notesynth/services/worldunis.py`). It only groups people: joining a class is still done by the student.

- Source: Hipo, *university-domains-list* - https://github.com/Hipo/university-domains-list
- Licence: MIT (Copyright (c) 2014-2025 Hipo). The full licence text is below.
- Snapshot date: the `fetched` field inside the JSON file.
- Refresh: double-click `REFRESH-UNIVERSITIES.command` (or run `scripts/refresh_universities.py`).

Changes from the source: kept only name, country and domains; removed a leading `www.` from domains; dropped
`com.edu` (a shared suffix, not one university).

---

The MIT License (MIT)

Copyright (c) 2014-2025 Hipo

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
