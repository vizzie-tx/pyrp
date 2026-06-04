#!/usr/bin/env python3

from pyrp.config import Config
from pyrp.pipeline import Pipeline


def main():
    cfg = Config()
    pipeline = Pipeline(cfg)
    pipeline.run()


if __name__ == "__main__":
    main()
