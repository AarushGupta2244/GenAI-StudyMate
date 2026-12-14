import streamlit as st

from config import MAX_FILE_SIZE_MB, MAX_PDF_PAGES, SUPPORTED_FILE_TYPES
from utils.gemini import get_gemini_service
from utils.pdf_processor import (
    extract_pdf_text,
    extract_pptx_text,
    split_text_into_chunks
)
from utils.helpers import count_words
from database import save_study_history


# ---------------- PAGE TITLE ----------------

st.title("📄 Document Summarizer")

st.caption(
    "Turn lengthy PDF and PowerPoint documents into "
    "clear and structured summaries."
)

st.divider()


# ---------------- DOCUMENT UPLOAD ----------------

uploaded_file = st.file_uploader(
    "Upload your PDF or PowerPoint document",
    type=SUPPORTED_FILE_TYPES,
    help=(
        f"Maximum file size: {MAX_FILE_SIZE_MB} MB | "
        f"Maximum pages/slides: {MAX_PDF_PAGES}"
    )
)


# ---------------- SUMMARY OPTIONS ----------------

col1, col2 = st.columns(2)

with col1:
    summary_style = st.selectbox(
        "Summary Style",
        [
            "Detailed Summary",
            "Short Summary",
            "Exam-Oriented Summary",
            "Chapter-wise Summary"
        ]
    )

with col2:
    language = st.selectbox(
        "Output Language",
        ["English", "Hindi", "Hinglish"]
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

        st.success(f"Uploaded: {uploaded_file.name}")

        if st.button(
            "✨ Generate Summary",
            type="primary",
            use_container_width=True
        ):

            try:

                # Extract document text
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

                # Split document into chunks
                chunks = split_text_into_chunks(
                    document_text,
                    chunk_size=12000,
                    overlap=500
                )

                if not chunks:
                    st.error("No readable text found in this document.")
                    st.stop()

                st.info(
                    f"{document_type} contains {total_pages} "
                    f"{page_label} and "
                    f"{count_words(document_text)} words."
                )

                # Gemini service
                gemini = get_gemini_service()

                style_instructions = {

                    "Detailed Summary": (
                        "Create a comprehensive summary with clear "
                        "headings, explanations and examples."
                    ),

                    "Short Summary": (
                        "Create a concise summary covering only "
                        "the most important information."
                    ),

                    "Exam-Oriented Summary": (
                        "Create exam preparation notes. Include "
                        "definitions, important concepts, key points "
                        "and likely exam topics."
                    ),

                    "Chapter-wise Summary": (
                        "Organize the summary chapter-wise or "
                        "section-wise where the document structure "
                        "allows it."
                    )
                }

                summaries = []

                progress = st.progress(0)

                # Summarize each chunk
                for index, chunk in enumerate(chunks):

                    prompt = f"""
                    Summarize the following part of a document.

                    Instructions:
                    - {style_instructions[summary_style]}
                    - Write the output in {language}.
                    - Preserve important facts, names, definitions and numbers.
                    - Do not add information that is not present in the text.
                    - Make the summary easy for a college student to understand.

                    Document: {uploaded_file.name}
                    Part: {index + 1} of {len(chunks)}

                    DOCUMENT TEXT:
                    {chunk}
                    """

                    part_summary = gemini.generate_response(
                        prompt=prompt,
                        system_instruction=(
                            "You are an expert academic document "
                            "summarization assistant."
                        )
                    )

                    summaries.append(part_summary)

                    progress.progress(
                        (index + 1) / len(chunks)
                    )

                # Combine summaries
                if len(summaries) == 1:

                    final_summary = summaries[0]

                else:

                    summaries_text = "\n\n".join(summaries)

                    combined_prompt = f"""
                    Combine the following summaries into one
                    well-organized final summary.

                    Requirements:
                    - Write in {language}.
                    - Remove repeated information.
                    - Preserve all important concepts.
                    - Use headings, bullet points and clear explanations.
                    - End with key takeaways.

                    SUMMARIES:
                    {summaries_text}
                    """

                    with st.spinner(
                        "Preparing your final summary..."
                    ):

                        final_summary = gemini.generate_response(
                            prompt=combined_prompt,
                            system_instruction=(
                                "You are an expert academic editor."
                            )
                        )

                # Save result in session
                st.session_state["latest_pdf_summary"] = final_summary
                st.session_state["latest_pdf_name"] = uploaded_file.name

                # Save study history
                save_study_history(
                    feature="Document Summarizer",
                    title=uploaded_file.name,
                    input_text=(
                        f"{document_type}: {uploaded_file.name}\n"
                        f"{page_label.capitalize()}: {total_pages}"
                    ),
                    output_text=final_summary
                )

                st.success("Your document summary is ready!")

            except Exception as error:

                st.error(
                    f"Unable to summarize document: {error}"
                )


# ---------------- DISPLAY SUMMARY ----------------

if st.session_state.get("latest_pdf_summary"):

    st.divider()

    st.subheader("📚 Generated Summary")

    st.markdown(
        st.session_state["latest_pdf_summary"]
    )

    st.download_button(
        label="⬇️ Download Summary",
        data=st.session_state["latest_pdf_summary"],
        file_name="StudyMate_Document_Summary.txt",
        mime="text/plain",
        use_container_width=True
    )
