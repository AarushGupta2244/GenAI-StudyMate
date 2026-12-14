import streamlit as st
import uuid
import re

from config import MAX_FILE_SIZE_MB, MAX_PDF_PAGES, SUPPORTED_FILE_TYPES

from utils.gemini import get_gemini_service

from utils.pdf_processor import (
    extract_pdf_text,
    extract_pptx_text,
    split_text_into_chunks
)

from database import save_chat_message


# ---------------- PAGE TITLE ----------------

st.title("🔍 Chat with Document")

st.caption(
    "Upload a PDF or PowerPoint document and ask questions "
    "about its contents."
)

st.divider()


# ---------------- SESSION STATE ----------------

if "pdf_chat_session" not in st.session_state:
    st.session_state.pdf_chat_session = str(uuid.uuid4())

if "pdf_chat_messages" not in st.session_state:
    st.session_state.pdf_chat_messages = []

if "pdf_chat_text" not in st.session_state:
    st.session_state.pdf_chat_text = ""

if "pdf_chat_chunks" not in st.session_state:
    st.session_state.pdf_chat_chunks = []

if "pdf_chat_filename" not in st.session_state:
    st.session_state.pdf_chat_filename = ""


# ---------------- DOCUMENT UPLOAD ----------------

uploaded_file = st.file_uploader(
    "Upload your PDF or PowerPoint",
    type=SUPPORTED_FILE_TYPES,
    help=(
        f"Maximum file size: {MAX_FILE_SIZE_MB} MB | "
        f"Maximum pages/slides: {MAX_PDF_PAGES}"
    )
)


# ---------------- PROCESS DOCUMENT ----------------

if uploaded_file:

    file_size_mb = uploaded_file.size / (1024 * 1024)

    if file_size_mb > MAX_FILE_SIZE_MB:

        st.error(
            f"File size exceeds the {MAX_FILE_SIZE_MB} MB limit."
        )

    else:

        is_pptx = uploaded_file.name.lower().endswith(".pptx")

        document_type = "PowerPoint" if is_pptx else "PDF"
        page_label = "slides" if is_pptx else "pages"

        if uploaded_file.name != st.session_state.pdf_chat_filename:

            try:

                with st.spinner(
                    f"Reading your {document_type} document..."
                ):

                    if is_pptx:
                        document_text, total_pages = extract_pptx_text(
                            uploaded_file
                        )
                    else:
                        document_text, total_pages = extract_pdf_text(
                            uploaded_file
                        )

                    chunks = split_text_into_chunks(
                        document_text,
                        chunk_size=5000,
                        overlap=400
                    )

                    st.session_state.pdf_chat_text = document_text
                    st.session_state.pdf_chat_chunks = chunks
                    st.session_state.pdf_chat_filename = uploaded_file.name
                    st.session_state.pdf_chat_messages = []
                    st.session_state.pdf_chat_session = str(uuid.uuid4())

                st.success(
                    f"{document_type} ready! "
                    f"{total_pages} {page_label} processed."
                )

            except Exception as error:

                st.error(
                    f"Unable to read document: {error}"
                )


# ---------------- RELEVANT TEXT SEARCH ----------------

def find_relevant_chunks(question, chunks, top_k=4):

    def tokenize(text):

        return set(
            re.findall(r"\b[a-zA-Z0-9]{3,}\b", text.lower())
        )

    question_words = tokenize(question)

    if not question_words:
        return chunks[:top_k]

    scored_chunks = []

    for index, chunk in enumerate(chunks):

        chunk_words = tokenize(chunk)

        overlap = len(
            question_words.intersection(chunk_words)
        )

        scored_chunks.append(
            (overlap, index, chunk)
        )

    scored_chunks.sort(
        key=lambda item: item[0],
        reverse=True
    )

    selected = [
        chunk
        for score, index, chunk in scored_chunks[:top_k]
        if score > 0
    ]

    return selected if selected else chunks[:top_k]


# ---------------- CHAT INTERFACE ----------------

if st.session_state.pdf_chat_text:

    st.success(
        f"📄 Currently chatting with: "
        f"**{st.session_state.pdf_chat_filename}**"
    )

    col1, col2 = st.columns([3, 1])

    with col1:

        st.caption(
            f"{len(st.session_state.pdf_chat_chunks)} "
            f"text sections available"
        )

    with col2:

        if st.button("Clear Chat"):

            st.session_state.pdf_chat_messages = []
            st.session_state.pdf_chat_session = str(uuid.uuid4())

            st.rerun()

    st.divider()

    # Display previous messages

    for message in st.session_state.pdf_chat_messages:

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

    # User question

    question = st.chat_input(
        "Ask anything about your document..."
    )

    if question:

        st.session_state.pdf_chat_messages.append({
            "role": "user",
            "content": question
        })

        save_chat_message(
            st.session_state.pdf_chat_session,
            "user",
            question
        )

        with st.chat_message("user"):

            st.markdown(question)

        relevant_chunks = find_relevant_chunks(
            question,
            st.session_state.pdf_chat_chunks
        )

        context = "\n\n".join(relevant_chunks)

        prompt = f"""
        Answer the user's question using the document context below.

        Rules:
        1. Base your answer on the supplied document context.
        2. Do not invent information.
        3. If the answer is not available in the supplied context,
           clearly say that it could not be found in the extracted sections.
        4. Explain the answer in simple student-friendly language.
        5. Use headings and bullet points when useful.

        DOCUMENT NAME:
        {st.session_state.pdf_chat_filename}

        DOCUMENT CONTEXT:
        {context}

        CONVERSATION:
        {chr(10).join(
            f"{m['role'].upper()}: {m['content']}"
            for m in st.session_state.pdf_chat_messages[-6:]
        )}

        USER QUESTION:
        {question}
        """

        with st.chat_message("assistant"):

            with st.spinner(
                "Searching your document and preparing an answer..."
            ):

                try:

                    gemini = get_gemini_service()

                    answer = gemini.generate_response(
                        prompt=prompt,
                        system_instruction=(
                            "You are StudyMate, an academic assistant "
                            "specialized in answering questions from documents."
                        )
                    )

                    st.markdown(answer)

                    st.session_state.pdf_chat_messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                    save_chat_message(
                        st.session_state.pdf_chat_session,
                        "assistant",
                        answer
                    )

                except Exception as error:

                    st.error(
                        f"Unable to generate answer: {error}"
                    )

else:

    st.info(
        "👆 Upload a PDF or PowerPoint document to start "
        "asking questions about it."
    )
