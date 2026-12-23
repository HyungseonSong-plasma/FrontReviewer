# FrontReviewer 1.0 owner-controlled publication

Both public engines are MIT-licensed. Source pins are in requirements.txt.
The private pilot qualification and reports remain private. Never add those
files or credentials to the public repositories or release artifacts.

1. Check availability and ownership of intended project names `principia-core`
   and `frontreviewer` on each index. A search/no result does not reserve a name.
2. Run public Principia and FrontReviewer validation, and verify the exact
   FrontReviewer commit in the private browser qualification. Preserve the
   qualification record separately. The stable version is a scoped stable API,
   not a guarantee of quality or complete product behavior on arbitrary apps.
3. On GitHub configure owner-controlled environments `github-release`,
   `testpypi` and `pypi`. For TestPyPI and PyPI separately configure account
   Trusted Publishers with workflow filename `publish.yml` and the matching
   environment:

   | Project | Owner | Repository |
   | --- | --- | --- |
   | principia-core | HyungseonSong-plasma | Principia |
   | frontreviewer | HyungseonSong-plasma | FrontReviewer |

   Never send API tokens by chat or commit them to GitHub. PyPI accounts and
   trusted publisher configuration require owner authorization. Verify names in
   the owner account before publication.
4. Run **Publish Principia manually** (version `1.0.0`, target `github` or
   `testpypi`, confirmation `PUBLISH`), then the equivalent FrontReviewer
   workflow with version `1.0.0`, exact already-qualified main commit SHA,
   chosen target and confirmation `PUBLISH`. Index publishing requires the
   matching Principia wheel already on that index and equivalent to the
   reviewed source build. Targets do not publish on push.
5. Confirm TestPyPI installation using explicitly downloaded verified wheels
   without resolving from mixed indexes. Only then select production PyPI in
   dependency order. Verify a fresh virtual environment can install using:

   ```sh
   python -m pip install frontreviewer==1.0.0
   python -m pip check
   frontreviewer --version
   ```

   This command is valid only after successful actual publication. GitHub
   source installation remains possible before index publication.

References: https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/
and https://packaging.python.org/en/latest/guides/using-testpypi/.
