# ADR-001: Retrieval, not classification

**Status:** Accepted · **Date:** 2026-11-28

## The problem
We need to tell which place a photo shows. New places get added every week.

## What we chose
Retrieval. The model turns each photo into an embedding (a list of numbers), and we find the closest reference photos in a FAISS index.

## Why
A classifier has one output per place, so adding a place means retraining the model. With retrieval, adding a place just means embedding its photos and adding them to the index. The weekly pipeline can grow coverage without touching the model.

## What it costs us
We have to keep the index and the model in step (see ADR-006), and we need a separate rule to decide when the closest match is "not close enough" (see ADR-004).
