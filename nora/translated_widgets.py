"""Synchronize Streamlit's formatted selection text on locale transitions only."""
import streamlit as st


def begin_language_render(language):
    state = st.session_state
    state["_refresh_choice_labels"] = state.get("_choice_language", language) != language
    state["_choice_language"] = language


def translated_choice(widget, label, options, *, key, **kwargs):
    """Resend the canonical choice so the browser replaces its previous wire label.

    Streamlit can keep the previous formatted string even after the options change.
    Leave absent or obsolete values to the widget's normal default handling.
    """
    state = st.session_state
    if state.get("_refresh_choice_labels") and key in state:
        value = state[key]
        values = value if isinstance(value, list) else [value]
        if all(v in options for v in values):
            state[key] = value
            # Avoid providing both session state and a non-default initial selection.
            kwargs.pop("default", None)
            if value is not None:
                kwargs.pop("index", None)
    return widget(label, options, key=key, **kwargs)
