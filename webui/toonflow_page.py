# -*- coding: utf-8 -*-
"""Streamlit entry that launches the immersive Toonflow Atelier UI."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components


def render_toonflow_page():
    st.markdown(
        """
        <style>
          .tf-wrap {
            border: 1px solid rgba(228,195,138,.25);
            border-radius: 24px;
            padding: 28px 28px 18px;
            background:
              radial-gradient(700px 220px at 10% 0%, rgba(139,124,255,.18), transparent 60%),
              linear-gradient(160deg, rgba(255,255,255,.04), rgba(255,255,255,.01));
          }
          .tf-wrap h2 {
            font-size: 2rem;
            letter-spacing: -0.03em;
            margin: 0 0 8px;
          }
          .tf-wrap p { color: rgba(250,248,242,.72); line-height: 1.7; }
          .tf-actions { display:flex; gap:12px; flex-wrap:wrap; margin-top: 18px; }
          .tf-actions a {
            display:inline-flex; align-items:center; gap:8px;
            text-decoration:none; border-radius:999px; padding:12px 18px; font-weight:700;
          }
          .tf-primary {
            color:#141018;
            background: linear-gradient(120deg, #e4c38a, #f7e4b8 45%, #b6a8ff);
          }
          .tf-ghost {
            color:#f4f0e8; border:1px solid rgba(244,240,232,.18);
          }
        </style>
        <div class="tf-wrap">
          <h2>Toonflow Atelier</h2>
          <p>
            官方 Toonflow-app 嵌入版：功能保持上游，界面套用 Atelier 皮肤。
            推荐在浏览器中打开完整工作台。
          </p>
          <div class="tf-actions">
            <a class="tf-primary" href="/toonflow/" target="_blank" rel="noreferrer">打开 Atelier 工作台</a>
            <a class="tf-ghost" href="/toonflow-app/" target="_blank" rel="noreferrer">直连上游</a>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption("若嵌入预览空白，请使用上方按钮在新标签打开。后端需运行在可访问 /toonflow/ 的服务上。")

    # Optional embedded preview when API server shares origin; may be empty under pure Streamlit.
    components.iframe("/toonflow/", height=720, scrolling=True)
