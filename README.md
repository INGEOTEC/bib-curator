# bib-curator

*In development.*

A Claude Code plugin that curates the bibliography of a LaTeX manuscript
through the whole life of a reference:

- **find** references by topic (OpenAlex, Semantic Scholar, arXiv);
- **add** an entry from its DOI or arXiv identifier, with a consistent key;
- **verify** that every cited entry has a `doi` or `url` that resolves, that
  its title, authors, and venue match CrossRef or arXiv, and that multiple
  citations are in chronological order;
- **enrich** entries with their abstracts (OpenAlex, arXiv, CrossRef,
  Semantic Scholar, CORE);
- **prune** the `.bib` to the entries actually cited.

The checks are scripts with tests, usable from the plugin's commands, from a
terminal, and from CI.

## Install

```
/plugin marketplace add INGEOTEC/plugins
/plugin install bib-curator@ingeotec
```

## License

Apache-2.0.
