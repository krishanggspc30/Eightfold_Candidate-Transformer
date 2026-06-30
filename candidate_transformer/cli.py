import os
import sys
import json
import argparse
import logging
from typing import List

# Ensure the current directory is in python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import CandidateTransformerPipeline

def setup_logging(verbose: bool):
    """
    Sets up the logging configuration. Logs to stderr.
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr
    )

def load_config(config_path: str) -> dict:
    """
    Loads projection configuration from a JSON file.
    If no path is specified, attempts to load the default config.
    """
    if not config_path:
        # Resolve path to default_config.json relative to cli.py
        current_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(current_dir, "config", "default_config.json")
        
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading configuration file '{config_path}': {e}", file=sys.stderr)
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(
        description="Multi-Source Candidate Data Transformer Pipeline CLI"
    )
    parser.add_argument(
        "--inputs",
        nargs="+",
        required=True,
        help="List of raw source files to process (CSV, JSON, TXT, PDF)."
    )
    parser.add_argument(
        "--config",
        help="Path to custom projection/validation config JSON file. Defaults to default_config.json."
    )
    parser.add_argument(
        "--output",
        help="Path to write the resulting JSON output. If omitted, prints to stdout."
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose DEBUG logging."
    )
    
    args = parser.parse_args()
    
    setup_logging(args.verbose)
    logger = logging.getLogger("cli")
    
    logger.info("Initializing Candidate Transformer CLI...")
    
    # Load configuration
    config = load_config(args.config)
    
    # Verify input files exist
    valid_inputs = []
    for file_path in args.inputs:
        if os.path.exists(file_path):
            valid_inputs.append(file_path)
        else:
            logger.warning(f"Input file '{file_path}' does not exist. Skipping.")
            
    if not valid_inputs:
        logger.error("No valid input files found to process. Exiting.")
        sys.exit(1)
        
    # Execute pipeline
    pipeline = CandidateTransformerPipeline(config)
    results = pipeline.run(valid_inputs)
    
    # Format and output results
    output_json = json.dumps(results, indent=2)
    
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(output_json)
            logger.info(f"Successfully wrote output to '{args.output}'.")
        except Exception as e:
            logger.error(f"Failed to write output to file '{args.output}': {e}")
            sys.exit(1)
    else:
        # Print directly to stdout
        print(output_json)

if __name__ == "__main__":
    main()
