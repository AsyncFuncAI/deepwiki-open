import asyncio
from collections.abc import AsyncIterator, Callable
from functools import partial

from api.chat import ChatStreamer, is_token_limit_error, prompt_builder
from api.config import configs, get_model_config, resolve_provider
from api.logger import get_logger
from api.prompts import (
    DEEP_RESEARCH_FINAL_ITERATION_PROMPT,
    DEEP_RESEARCH_FIRST_ITERATION_PROMPT,
    DEEP_RESEARCH_INTERMEDIATE_ITERATION_PROMPT,
    SIMPLE_CHAT_SYSTEM_PROMPT,
)
from api.rag import RAG, count_tokens, repo_index_exist
from api.repository import Repo
from api.schemas.base import RepoRequestBase
from api.services.deep_research import (
    is_continue_research_prompt,
    latest_research_topic,
)
from api.schemas import ChatCompletionRequest

logger = get_logger(__name__)


# Maximum token limit for embedding models
MAX_INPUT_TOKENS = 7500  # Safe threshold below 8192 token limit


class RepoNotIndexedError(ValueError):
    """Raised when a chat request arrives before the repo has been indexed."""


_RAG_CACHE = {}


async def prepare_repo_index(
    request: RepoRequestBase,
) -> RAG:
    # Same rule as research_chat: an omitted provider means the deployment
    # default, not Google. The RAG embedder lives on its own provider entry, so
    # this has to be resolved before it reaches the cache key and the embedder.
    provider = resolve_provider(request.provider)
    _ck = (
        request.repo_url,
        request.type,
        request.token,
        provider,
        request.model,
        tuple(sorted(request.excluded_dirs or [])),
        tuple(sorted(request.excluded_files or [])),
        tuple(sorted(request.included_dirs or [])),
        tuple(sorted(request.included_files or [])),
    )
    if _ck in _RAG_CACHE:
        logger.info("Reusing cached RAG retriever for %s", request.repo_url)
        return _RAG_CACHE[_ck]
    rag = await asyncio.to_thread(
        RAG,
        provider=provider,
        model=request.model,
    )
    # Extract custom file filter parameters if provided
    if request.excluded_dirs:
        logger.info(f"Using custom excluded directories: {request.excluded_dirs}")
    if request.excluded_files:
        logger.info(f"Using custom excluded files: {request.excluded_files}")
    if request.included_dirs:
        logger.info(f"Using custom included directories: {request.included_dirs}")
    if request.included_files:
        logger.info(f"Using custom included files: {request.included_files}")

    await rag.aprepare_retriever(
        request.repo_url,
        request.type,
        request.token,
        excluded_files=request.excluded_files,
        excluded_dirs=request.excluded_dirs,
        included_files=request.included_files,
        included_dirs=request.included_dirs,
    )
    _RAG_CACHE[_ck] = rag
    return rag


async def research_chat(
    request: ChatCompletionRequest,
) -> AsyncIterator[str]:
    # Resolve once: the token counter, the model config and the streamer must all
    # agree, otherwise an omitted provider silently falls back to Google and
    # fails on installs that only configured another vendor.
    provider = resolve_provider(request.provider)
    input_too_large = False
    if request.messages and len(request.messages) > 0:
        last_message = request.messages[-1]
        if hasattr(last_message, "content") and last_message.content:
            tokens = count_tokens(last_message.content, embedder_type=provider)
            logger.info(f"Request size: {tokens} tokens")
            if tokens > MAX_INPUT_TOKENS:
                logger.warning(
                    f"Request exceeds recommended token limit ({tokens} > {MAX_INPUT_TOKENS})"
                )
                input_too_large = True

    repo = Repo(repo_url=request.repo_url, repo_type=request.type)
    if not repo_index_exist(repo=repo):
        logger.warning(
            "Repo %s is not indexed yet. Call `/repo/prepare` first if encounter Timeout",
            repo.name,
        )

    try:
        rag = await prepare_repo_index(request=request)
        logger.info("Retriever prepared for %s", request.repo_url)

    except ValueError as e:
        if "No valid documents with embeddings found" in str(e):
            logger.error(f"No valid embeddings found: {str(e)}")
            raise e
        else:
            logger.error("ValueError preparing retriever: %s", str(e))
            raise e
    except Exception as e:
        logger.error("Error preparing retriever: %s", str(e))
        raise e

    if not request.messages:
        raise ValueError("No messages provided")

    last_message = request.messages[-1]
    is_deep_research = last_message.mode == "deep_research"

    if last_message.role != "user":
        raise ValueError("Last message must be from the user")

    # Build history from this request only: the RAG object is shared across requests.
    conversation_history = ""
    for i in range(0, len(request.messages) - 1, 2):
        user_msg = request.messages[i]
        assistant_msg = request.messages[i + 1]

        if user_msg.role == "user" and assistant_msg.role == "assistant":
            conversation_history += f"<turn>\n<user>{user_msg.content}</user>\n<assistant>{assistant_msg.content}</assistant>\n</turn>\n"

    if is_deep_research:
        logger.info(
            "Deep Research request detected - iteration %d", request.research_iteration
        )

        # The client uses this exact prompt for automatic continuation. Resolve
        # it to the latest research question, not the first user turn in the chat.
        if is_continue_research_prompt(last_message.content):
            original_topic = latest_research_topic(request.messages)
            if original_topic:
                last_message.content = original_topic
                logger.info(f"Using current research topic: {original_topic}")

    # Get the query from the last message
    query = last_message.content

    # Only retrieve documents if input is not too large
    context_text = ""

    if not input_too_large:
        try:
            rag_query = query
            # Try to perform RAG retrieval
            try:
                # This will use the actual RAG implementation
                retrieved_documents = await rag.acall(
                    rag_query, language=request.language
                )

                if retrieved_documents and retrieved_documents[0].documents:
                    # Format context for the prompt in a more structured way
                    documents = retrieved_documents[0].documents
                    logger.info(f"Retrieved {len(documents)} documents")

                    # Group documents by file path
                    docs_by_file = {}
                    for doc in documents:
                        file_path = doc.meta_data.get("file_path", "unknown")
                        if file_path not in docs_by_file:
                            docs_by_file[file_path] = []
                        docs_by_file[file_path].append(doc)

                    # Format context text with file path grouping
                    context_parts = []
                    for file_path, docs in docs_by_file.items():
                        # Add file header with metadata
                        header = f"## File Path: {file_path}\n\n"
                        # Add document content, annotating each chunk with its
                        # real line range when available so the model can cite lines.
                        chunk_texts = []
                        for doc in docs:
                            start_line = doc.meta_data.get("start_line")
                            end_line = doc.meta_data.get("end_line")
                            if start_line and end_line:
                                chunk_texts.append(
                                    f"[lines {start_line}-{end_line}]\n{doc.text}"
                                )
                            else:
                                chunk_texts.append(doc.text)
                        content = "\n\n".join(chunk_texts)

                        context_parts.append(f"{header}{content}")

                    # Join all parts with clear separation
                    context_text = "\n\n" + "-" * 10 + "\n\n".join(context_parts)
                else:
                    logger.warning("No documents retrieved from RAG")
            except Exception as e:
                logger.error(f"Error in RAG retrieval: {str(e)}")
        except Exception as e:
            logger.error(f"Error retrieving documents: {str(e)}")
            context_text = ""

    # Get repository information
    repo_url = request.repo_url
    repo_name = repo_url.split("/")[-1] if "/" in repo_url else repo_url

    # Determine repository type
    repo_type = request.type

    # Get language information
    language_code = request.language or configs["lang_config"]["default"]
    supported_langs = configs["lang_config"]["supported_languages"]
    language_name = supported_langs.get(language_code, "English")

    # Create system prompt
    if is_deep_research:
        # Check if this is the first iteration
        is_first_iteration = request.research_iteration == 1

        # Check if this is the final iteration
        is_final_iteration = request.research_iteration >= 5

        if is_first_iteration:
            system_prompt = DEEP_RESEARCH_FIRST_ITERATION_PROMPT.format(
                repo_type=repo_type,
                repo_url=repo_url,
                repo_name=repo_name,
                language_name=language_name,
            )
        elif is_final_iteration:
            system_prompt = DEEP_RESEARCH_FINAL_ITERATION_PROMPT.format(
                repo_type=repo_type,
                repo_url=repo_url,
                repo_name=repo_name,
                language_name=language_name,
            )
        else:
            system_prompt = DEEP_RESEARCH_INTERMEDIATE_ITERATION_PROMPT.format(
                repo_type=repo_type,
                repo_url=repo_url,
                repo_name=repo_name,
                research_iteration=request.research_iteration,
                language_name=language_name,
            )
    else:
        system_prompt = SIMPLE_CHAT_SYSTEM_PROMPT.format(
            repo_type=repo_type,
            repo_url=repo_url,
            repo_name=repo_name,
            language_name=language_name,
        )

    async def stream_and_fallback(
        streamer: ChatStreamer,
        prompt_func: Callable[[], str],
        simplified_prompt_func: Callable[[], str],
    ) -> AsyncIterator[str]:
        try:
            async for chunk in streamer.respond_stream(prompt_func()):
                yield chunk
        except Exception as e:
            if is_token_limit_error(e):
                logger.warning("Token limit exceeded, retrying without context")
                try:
                    async for chunk in streamer.respond_stream(
                        simplified_prompt_func()
                    ):
                        yield chunk
                except Exception as e2:
                    logger.error("Error in fallback streaming response: %s", str(e2))
                    yield (
                        "\nI apologize, but your request is too large for me to process. "
                        "Please try a shorter query or break it into smaller parts."
                    )
            else:
                # Some SDKs raise with an empty message (a missing API key is the
                # usual cause), which surfaced as "Error with google API: " with
                # nothing after it. Always show at least the exception type.
                detail = str(e).strip() or type(e).__name__
                error_str = f"Error with {provider} API: {detail}"
                logger.error(error_str, exc_info=True)
                if streamer.error_hint:
                    error_str += f"\n\n{streamer.error_hint}"
                yield "\n" + error_str

    model_config = get_model_config(provider, request.model)["model_kwargs"]
    chat_streamer = ChatStreamer.create(
        provider=provider,
        model=request.model,
        model_config=model_config,
    )

    prompt_kwargs = {
        "system_prompt": system_prompt,
        "query": query,
        "conversation_history": conversation_history,
        "context": context_text,
    }

    prompt_func = partial(prompt_builder, **prompt_kwargs, simplify=False)
    simplified_prompt_func = partial(prompt_builder, **prompt_kwargs, simplify=True)

    return stream_and_fallback(
        streamer=chat_streamer,
        prompt_func=prompt_func,
        simplified_prompt_func=simplified_prompt_func,
    )
