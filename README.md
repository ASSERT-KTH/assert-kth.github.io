Research Group Web Site Template
================================

This is a [Jekyll][]-based Web site intended for research groups. Your group should be able to get up and running with minimal fuss.

<p align="center">
<img src="screenshot.png" width="387" height="225" alt="screenshot of the template">
</p>

This project originated at the University of Washington.  You can see the machinery working live at [our site][sampa].

This work is licensed under a [Creative Commons Attribution-NonCommercial 4.0 International License][license].

[sampa]: http://sampa.cs.washington.edu/
[license]: https://creativecommons.org/licenses/by-nc/4.0/


Features
--------

* Thanks to [Jekyll][], content is just text files. So even faculty should be able to figure it out.
* Publications list generated from DiVA and arXiv.
* Personnel list. Organize your professors, students, staff, and alumni.
* Easily extensible navigation bar.
* Responsive (mobile-ready) design based on [Bootstrap][].

[Bootstrap]: http://getbootstrap.com/


Setup
-----

1. Install the dependencies. You will need [Python][], [bibble][] (`pip install bibble`), and [Jekyll][] (`gem install jekyll`).
2. [Fork][] this repository on GitHub.
3. Clone the fork to your own machine: `git clone git@github.com:yourgroup/research-group-web.git`.
4. Add an "upstream" remote for the original repository so you can stay abreast of bugfixes: `git remote add upstream https://github.com/uwsampa/research-group-web.git`.
5. Customize. Start with the `_config.yml` file, where you enter the name of the site and its URL.
6. Type `make` to build the site and then run `make serve` to view your site.
7. Keep adding content. See below for instructions for each of the various sections.
8. Periodically pull from the upstream repository: `git pull upstream master`.

[Python]: https://www.python.org/
[Fork]: https://github.com/uwsampa/research-group-web/fork


Publication List
----------------

The publications page is generated at each site build: `make` runs `bib/fetch-pubs.py`, which takes the union of [DiVA](https://kth.diva-portal.org/) and [arXiv](https://arxiv.org/) for the people in `_data/people.yml`, since 2018. No publication is stored in this repository: to add or correct a paper, do it in DiVA or on arXiv, and it shows up at the next build. If one of the two is down, the build fails and the online site stays as it is.

The fields used in `_data/people.yml` are:

- `diva_id:` The KTH id of the person in DiVA (`u1...`), shown in the DiVA CSV export after the author's name.
- `arxiv_name:` The author name to search on arXiv. Leave it out when other arXiv authors have the same name: the papers are then found through co-authors.
- `from:`, `until:` Years in the team. `until` is mandatory for alumni: only papers that first appeared in that period are listed.

Links to code repositories come from the `CITATION.cff` files of the public ASSERT-KTH repositories: the paper in `preferred-citation`, and further papers in `references`, are matched by DOI, arXiv identifier or title. When the code of a paper is in a folder of the repository, put its URL in the `repository-code` field of that entry. `_data/code.yml` is the fallback, for repositories elsewhere. Reading `CITATION.cff` needs a GitHub token (`GITHUB_TOKEN=$(gh auth token) make`); without one, the build only uses the fallback.

Author names on the page link to Google Scholar profiles listed in `_data/scholar.yml`, keyed by the name as it appears on the page. Authors without an entry are shown as plain text; add a line to link one.


Personnel
---------

People are listed in a [YAML][] file in `_data/people.yml`. You can list the name, link, bio, role, and `keywords` of each person. The keywords (3 to 5 research topics) are shown under the name of current members, so that students can find the right supervisor. The [team dashboard](dashboard/README.md) uses the same list. Roles (e.g., "Faculty", "Staff", and "Students") are defined in `_config.yml`.

[YAML]: https://en.wikipedia.org/wiki/YAML


Building
--------

The requirements for building the site are:

* [Jekyll][]: run `gem install jekyll`
* [bibble][]: available on `pip`
* ssh and rsync, only if you want to deploy directly.

`make` compiles the bibliography and the website content to the `_site`
directory. To preview the site, run `jekyll serve`` and head to
http://0.0.0.0:5000.


Deploying to Your Sever
-----------------------

To set up deployments, edit the Makefile and look for the lines where `HOST` and `DIR` are defined. Change these to the host where your HTML files should be copied to.

To upload a new version of the site via rsync over ssh, type `make deploy`. A web hook does this automatically when you push to GitHub. Be aware that the Makefile is configured to have rsync delete stray files from the destination directory.

[Jekyll]: http://jekyllrb.com/
[bibble]: https://github.com/sampsyo/bibble/
