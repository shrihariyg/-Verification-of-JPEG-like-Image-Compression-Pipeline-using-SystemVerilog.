# Streaming JPEG Compression Pipeline and SystemVerilog Simulation

This repository contains the RTL implementation and SystemVerilog testbenches for a high-performance streaming JPEG-like compression pipeline. The design features natural backpressure handling using AXI4-Stream interfaces and is oriented entirely around simulation verification.

## Features
- Complete synthesizable standard JPEG compression pipeline.
- Performs Image -> Hex, Hardware Simulation (Verilog), and Hex -> JPEG extraction.
- High-fidelity visual output (> 30 dB PSNR) perfectly matching baseline software implementations.
- Features real 2D Discrete Cosine Transform (DCT) computing standard basis functions, a parallel pipelined Block Aligner, Zig-Zag reordering memory, and full-spec Huffman Encoder.
- **Pipelined Datapath**: End-to-end streaming architecture handling block alignment, Discrete Cosine Transform (DCT), Quantization, and Entropy Coding.
- **AXI4-Stream Interfaces**: Standard master/slave handshaking natively supports pipeline stalls without data loss.
- **Robust Verification**: Features intelligent dynamic stimulus in Vivado SystemVerilog simulation and verification scripts.

## Directory Structure
- `rtl/`: Core RTL components (SystemVerilog) implementing the JPEG pipeline.
- `tb/`: Self-contained SystemVerilog testbenches for simulation in Vivado.
- `scripts/`: Python tools and TCL scripts to automate simulation and project creation.
- `data/`: Test images, hex files, and simulation output files.
- `docs/`: Comprehensive project documentation and user manual.

## Running Verification

To automatically create a Vivado project and run the simulation:
```bash
vivado -mode batch -source create_project.tcl
```
Alternatively, if you only want to run a quick behavioral simulation without saving a project:
```bash
vivado -mode batch -source scripts/run_simulation.tcl
```

### End-to-End Image Validation
To validate the resulting bitstream against the reference software model, reconstruct the JPEG image, and calculate the PSNR:
```bash
# Set PYTHONPATH and execute the diagnostic tool
$env:PYTHONPATH="."
python -X utf8 scripts/diagnose.py
```

## Documentation
Please refer to the `docs/` folder for in-depth documentation:
- `user_manual.md`: Detailed operations, signals, and interface specifications.
- `project_documentation.txt`: Underlying architecture, mathematics, and pipeline details.

