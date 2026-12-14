import streamlit as st

from config import MAX_FILE_SIZE_MB, MAX_PDF_PAGES, SUPPORTED_FILE_TYPES

from utils.gemini import get_gemini_service
from utils.helpers import validate_input, create_title

from utils.pdf_processor import (
    extract_pdf_text,
    extract_pptx_text,
    split_text_into_chunks
)

from database import save_study_history


# ---------------- PAGE TITLE ----------------

st.title("📝 AI Notes Generator")

st.caption(
    "Generate organized, exam-ready notes from any topic "
    "or your PDF and PowerPoint documents."
)

st.divider()


# ---------------- GENERATION MODE ----------------

mode = st.radio(
    "Choose Notes Generation Method",
    [
        "Topic-Based Notes",
        "Document-Based Notes"
    ],
    horizontal=True
)

st.divider()


# ---------------- COMMON SETTINGS ----------------

col1, col2 = st.columns(2)

with col1:

    note_style = st.selectbox(
        "Notes Format",
        [
            "Detailed Study Notes",
            "Short Revision Notes",
            "Exam-Oriented Notes",
            "Beginner-Friendly Notes"
        ]
    )

with col2:

    language = st.selectbox(
        "Language",
        ["English", "Hindi", "Hinglish"]
    )

detail_level = st.selectbox(
    "Detail Level",
    ["Short", "Medium", "Detailed"]
)


# ---------------- TOPIC-BASED NOTES ----------------

if mode == "Topic-Based Notes":

    st.subheader("📚 Generate Notes from a Topic")

    topic = st.text_input(
        "Enter your topic",
        placeholder="e.g. Operating System, DBMS, Artificial Intelligence"
    )

    subject = st.text_input(
        "Subject (Optional)",
        placeholder="e.g. Computer Science"
    )

    additional_instructions = st.text_area(
        "Additional Instructions (Optional)",
        placeholder="e.g. Include examples and important exam questions."
    )

    if st.button(
        "✨ Generate Study Notes",
        type="primary",
        use_container_width=True
    ):

        is_valid, error_message = validate_input(topic, "topic")

        if not is_valid:

            st.warning(error_message)

        else:

            prompt = f"""
            Create high-quality academic study notes for a college student.

            TOPIC: {topic}
            SUBJECT: {subject if subject else "Not specified"}
            FORMAT: {note_style}
            DETAIL LEVEL: {detail_level}
            LANGUAGE: {language}

            ADDITIONAL INSTRUCTIONS:
            {additional_instructions if additional_instructions else "None"}

            Follow this structure wherever relevant:

            1. Topic Introduction
            2. Important Definitions
            3. Core Concepts and Explanations
            4. Types or Classifications
            5. Working or Step-by-Step Process
            6. Examples
            7. Advantages and Disadvantages
            8. Important Exam Points
            9. Quick Revision Summary
            10. Important Questions

            REQUIREMENTS:
            - Include only relevant sections.
            - Use clear headings and bullet points.
            - Highlight important terminology.
            - Explain concepts accurately.
            - Make notes easy to revise before examinations.
            """

            try:

                with st.spinner("Preparing your study notes..."):

                    gemini = get_gemini_service()

                    notes = gemini.generate_response(
                        prompt=prompt,
                        system_instruction=(
                            "You are an expert university professor "
                            "and academic notes creator."
                        )
                    )

                st.session_state["generated_notes"] = notes
                st.session_state["generated_notes_topic"] = topic

                save_study_history(
                    feature="AI Notes Generator",
                    title=create_title(topic),
                    input_text=prompt,
                    output_text=notes
                )

                st.success("Your study notes are ready!")

            except Exception as error:

                st.error(f"Unable to generate notes: {error}")


# ---------------- DOCUMENT-BASED NOTES ----------------

else:

    st.subheader("📄 Generate Notes from a Document")

    uploaded_file = st.file_uploader(
        "Upload your PDF or PowerPoint document",
        type=SUPPORTED_FILE_TYPES,
        help=(
            f"Maximum file size: {MAX_FILE_SIZE_MB} MB | "
            f"Maximum pages/slides: {MAX_PDF_PAGES}"
        )
    )

    if uploaded_file:

        file_size_mb = uploaded_file.size / (1024 * 1024)

        if file_size_mb > MAX_FILE_SIZE_MB:

            st.error(
                f"File exceeds the {MAX_FILE_SIZE_MB} MB limit."
            )

        else:

            if st.button(
                "✨ Generate Notes from Document",
                type="primary",
                use_container_width=True
            ):

                try:

                    is_pptx = uploaded_file.name.lower().endswith(".pptx")

                    document_type = (
                        "PowerPoint" if is_pptx else "PDF"
                    )

                    # Extract document text

                    with st.spinner(
                        f"Reading your {document_type}..."
                    ):

                        if is_pptx:

                            document_text, total_pages = extract_pptx_text(
                                uploaded_file
                            )

                            page_label = "slides"

                        else:

                            document_text, total_pages = extract_pdf_text(
                                uploaded_file
                            )

                            page_label = "pages"

                    # Split document into chunks

                    chunks = split_text_into_chunks(
                        document_text,
                        chunk_size=12000,
                        overlap=500
                    )

                    if not chunks:

                        st.error("No readable text found in the document.")
                        st.stop()

                    st.info(
                        f"Document contains {total_pages} {page_label}. "
                        f"Processing {len(chunks)} sections."
                    )

                    gemini = get_gemini_service()

                    generated_parts = []

                    progress = st.progress(0)

                    # Generate notes for each section

                    for index, chunk in enumerate(chunks):

                        prompt = f"""
                        Create academic study notes from this document section.

                        DOCUMENT: {uploaded_file.name}
                        SECTION: {index + 1} of {len(chunks)}

                        NOTES FORMAT: {note_style}
                        DETAIL LEVEL: {detail_level}
                        LANGUAGE: {language}

                        REQUIREMENTS:
                        - Use only information from the provided document.
                        - Preserve important definitions and concepts.
                        - Use headings and bullet points.
                        - Include examples when available.
                        - Do not invent facts.
                        - Make the notes easy for students to understand.

                        DOCUMENT CONTENT:
                        {chunk}
                        """

                        part_notes = gemini.generate_response(
                            prompt=prompt,
                            system_instruction=(
                                "You are an expert academic notes creator. "
                                "Create accurate notes using the supplied "
                                "document content."
                            )
                        )

                        generated_parts.append(part_notes)

                        progress.progress(
                            (index + 1) / len(chunks)
                        )

                    # Combine notes

                    if len(generated_parts) == 1:

                        final_notes = generated_parts[0]

                    else:

                        combined_notes = "\n\n".join(generated_parts)

                        final_prompt = f"""
                        Combine the following section-wise notes
                        into one organized academic document.

                        FORMAT: {note_style}
                        DETAIL LEVEL: {detail_level}
                        LANGUAGE: {language}

                        REQUIREMENTS:
                        - Remove repeated information.
                        - Preserve all important concepts.
                        - Organize notes with proper headings.
                        - Include a quick revision summary.
                        - Do not add unsupported information.

                        SECTION NOTES:
                        {combined_notes}
                        """

                        with st.spinner("Organizing your final notes..."):

                            final_notes = gemini.generate_response(
                                prompt=final_prompt,
                                system_instruction=(
                                    "You are an expert academic editor."
                                )
                            )

                    # Save generated notes

                    st.session_state["generated_notes"] = final_notes

                    st.session_state["generated_notes_topic"] = (
                        uploaded_file.name
                    )

                    save_study_history(
                        feature="Document-Based Notes Generator",
                        title=create_title(uploaded_file.name),
                        input_text=(
                            f"Document: {uploaded_file.name}\n"
                            f"Type: {document_type}\n"
                            f"{page_label.capitalize()}: {total_pages}"
                        ),
                        output_text=final_notes
                    )

                    st.success("Your document notes are ready!")

                except Exception as error:

                    st.error(
                        f"Unable to generate document notes: {error}"
                    )


# ---------------- DISPLAY NOTES ----------------

if st.session_state.get("generated_notes"):

    st.divider()

    st.subheader(
        f"📚 Notes: "
        f"{st.session_state.get('generated_notes_topic', 'Study Notes')}"
    )

    notes = st.session_state["generated_notes"]

    st.markdown(notes)

    st.download_button(
        "⬇️ Download Notes",
        data=notes,
        file_name="StudyMate_Notes.md",
        mime="text/markdown",
        use_container_width=True
    )
