import os
import uuid
import logging
import pandas as pd
from typing import List
from langchain_community.document_loaders import CSVLoader
from rag_pipeline.processors.base import BaseProcessor, ParentChunkData

logger = logging.getLogger(__name__)

class TabularProcessor(BaseProcessor):
    async def extract_text(self, file_path: str) -> str:
        """Returns the file path. Tabular files are processed dynamically in create_parent_chunks."""
        return file_path

    async def create_parent_chunks(self, content: str, file_name: str) -> List[ParentChunkData]:
        """
        Processes CSV/XLSX file.
        For XLSX: splits sheets into temporary CSV files, loads via CSVLoader.
        For CSV: loads directly via CSVLoader.
        Groups CSV rows into parent chunks by token size and saves matching child chunks in metadata.
        """
        file_path = content
        _, ext = os.path.splitext(file_name.lower())
        logger.info(f"[Tabular Processor] Processing file '{file_name}' (ext: {ext})")
        
        temp_csvs = []
        
        try:
            if ext == ".xlsx":
                # Step 1: Read all sheets using pandas
                logger.info(f"[Tabular Processor] Reading sheets from Excel file: {file_path}")
                excel_data = pd.read_excel(file_path, sheet_name=None)
                logger.info(f"[Tabular Processor] Excel file has {len(excel_data)} sheets: {list(excel_data.keys())}")
                
                for sheet_name, df in excel_data.items():
                    if df.empty:
                        logger.warning(f"[Tabular Processor] Sheet '{sheet_name}' is empty, skipping.")
                        continue
                    
                    # Generate temporary CSV file path
                    temp_filename = f"{sheet_name}_{uuid.uuid4().hex}_temp.csv"
                    temp_filepath = os.path.join(os.path.dirname(file_path), temp_filename)
                    
                    # Save to CSV
                    logger.debug(f"[Tabular Processor] Exporting sheet '{sheet_name}' ({len(df)} rows) to temporary CSV: {temp_filepath}")
                    df.to_csv(temp_filepath, index=False)
                    temp_csvs.append((temp_filepath, sheet_name))
            else:
                # For CSV, process directly
                temp_csvs.append((file_path, "default"))

            parent_chunks = []
            chunk_idx = 0
            
            # Step 2 & 3: Process each CSV using CSVLoader and group
            for csv_path, sheet_name in temp_csvs:
                logger.info(f"[Tabular Processor] Loading CSV data from path: {csv_path} (sheet: '{sheet_name}')")
                loader = CSVLoader(file_path=csv_path)
                docs = loader.load()
                
                logger.info(f"[Tabular Processor] Loaded {len(docs)} rows from '{sheet_name}' using CSVLoader.")
                if not docs:
                    continue
                
                # Context Header
                header_context = f"File: {file_name}"
                if ext == ".xlsx":
                    header_context += f" | Sheet: {sheet_name}"
                header_context += "\n---\n"
                
                current_parent_rows = []
                current_token_count = 0
                max_parent_tokens = 2048 # Max token count for tabular parent chunk
                
                logger.info(f"[Tabular Processor] Grouping rows into parent chunks (Limit: {max_parent_tokens} tokens)...")
                for doc in docs:
                    row_content = doc.page_content
                    row_tokens = self.count_tokens(row_content)
                    
                    # If single row exceeds the limit, we still put it in its own chunk
                    if current_token_count + row_tokens > max_parent_tokens and current_parent_rows:
                        # Package current parent chunk
                        parent_text = header_context + "\n\n".join(current_parent_rows)
                        child_contents = [header_context + row for row in current_parent_rows]
                        
                        logger.debug(f"[Tabular Processor] Packaging parent chunk index {chunk_idx} with {len(current_parent_rows)} rows ({current_token_count} tokens).")
                        metadata = {
                            "source": file_name,
                            "sheet": sheet_name,
                            "type": "tabular",
                            "child_chunks": child_contents # Store pre-generated child chunks
                        }
                        
                        parent_chunks.append(
                            ParentChunkData(content=parent_text, chunk_index=chunk_idx, metadata=metadata)
                        )
                        chunk_idx += 1
                        
                        # Reset for next parent chunk
                        current_parent_rows = [row_content]
                        current_token_count = row_tokens
                    else:
                        current_parent_rows.append(row_content)
                        current_token_count += row_tokens
                
                # Package any remaining rows
                if current_parent_rows:
                    parent_text = header_context + "\n\n".join(current_parent_rows)
                    child_contents = [header_context + row for row in current_parent_rows]
                    
                    metadata = {
                        "source": file_name,
                        "sheet": sheet_name,
                        "type": "tabular",
                        "child_chunks": child_contents
                    }
                    
                    parent_chunks.append(
                        ParentChunkData(content=parent_text, chunk_index=chunk_idx, metadata=metadata)
                    )
                    chunk_idx += 1

            return parent_chunks

        finally:
            # Step 6: Cleanup temporary CSV files
            if ext == ".xlsx":
                for csv_path, _ in temp_csvs:
                    if os.path.exists(csv_path):
                        try:
                            os.remove(csv_path)
                        except Exception as e:
                            logger.error(f"[Tabular Processor] Error removing temp CSV file {csv_path}: {e}")
