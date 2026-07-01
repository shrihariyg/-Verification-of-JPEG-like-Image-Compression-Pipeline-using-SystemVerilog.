# User Manual: JPEG Compression RTL Core

## 1. Introduction
This core provides a high-performance, standard-compliant streaming JPEG-like compression pipeline. It converts raw 8-bit grayscale pixel streams into a Huffman-encoded JPEG bitstream using the AXI4-Stream protocol.

## 2. Technical Specifications
* **Input Format**: 8-bit Grayscale (0-255).
* **Internal DCT Precision**: 16-bit signed coefficients (to prevent rounding and truncation errors).
* **Internal Quantizer Precision**: 12-bit signed coefficients (standard compliant).
* **Quantization**: Standard Luminance (Standard Quality).
* **Entropy Coding**: Huffman (DC Prediction + AC RLE) with stream flushing.
* **Interface**: AXI4-Stream (TVALID, TREADY, TLAST, TDATA).
* **Target Frequency**: 100 MHz (for simulation).

## 3. Module Interface (`jpeg_dut_top`)
| Signal Name | Direction | Width | Description |
| :--- | :--- | :--- | :--- |
| `clk` | Input | 1 | System clock. |
| `rst_n` | Input | 1 | Active-low asynchronous reset. |
| `s_axis_tdata` | Input | 8 | Raw pixel data (0-255). |
| `s_axis_tvalid` | Input | 1 | High when input data is valid. |
| `s_axis_tready` | Output | 1 | High when the core can accept data. |
| `s_axis_tlast` | Input | 1 | (Optional) End-of-frame signal. |
| `m_axis_tdata` | Output | 8 | Compressed Huffman byte stream. |
| `m_axis_tvalid` | Output | 1 | High when output byte is valid. |
| `m_axis_tready` | Input | 1 | High if the receiver is ready. |
| `m_axis_tlast` | Output | 1 | Asserted on the last byte of an 8x8 block bitstream. |

## 4. Operation Flow
### 4.1 Input Requirements
Pixels must be fed in scanline order. The `block_aligner` automatically handles 8x8 block grouping. If a frame ends abruptly, the core will pad the remaining pixels of the current 8x8 block with the last received pixel value.

### 4.2 Data Processing Pipeline
1. **Level Shift**: Input pixels are shifted from `[0, 255]` to `[-128, 127]`.
2. **DCT**: 2D Discrete Cosine Transform converts pixels to the frequency domain using a row-column decomposition.
3. **Quantization**: Coefficients are divided by the standard luminance table.
4. **Zig-Zag**: Reorders the 2D block into a 1D array to group zeros and prioritize low-frequency components.
5. **Huffman Encoding**: Generates the bitstream using standard JPEG Huffman tables.

### 4.3 Output Stream
The output is a raw Huffman bitstream. It does not include JPEG headers (SOI, DQT, DHT, SOF, SOS), which must be appended by a software wrapper to form a standard `.jpg` file.

## 5. Simulation & Validation Guide
You can compile and run the Vivado simulation using the provided TCL scripts:
```bash
# Clean project and run full simulation to generate data/output_bits.hex
vivado -mode batch -source scripts/run_simulation.tcl
```
To validate the resulting bitstream against the reference software model, reconstruct the JPEG image, and calculate the PSNR:
```bash
# Set PYTHONPATH and execute the diagnostic tool
$env:PYTHONPATH="."
python -X utf8 scripts/diagnose.py
```
This validation script confirms that:
* The RTL bitstream matches the software reference model byte-for-byte.
* The reconstructed image achieves a PSNR > 30 dB relative to the original image.

## 6. Simulation Project Generation
1. Execute `vivado -mode batch -source create_project.tcl` to generate the simulation project.
2. In the Vivado GUI, open the generated project under `vivado_project/jpeg_project.xpr`.
3. Run behavioral simulation to view waveforms and trace module execution.

## 7. Troubleshooting
* **Pipeline Stalls**: Ensure `m_axis_tready` is driven high. The core handles backpressure using standard AXI-Stream handshakes and will automatically lower `s_axis_tready` when output stalls.
* **Low PSNR / Distorted Output**: Ensure the quantizer is using the standard round-half-up logic (`mult_res + 32'sd32768`). Changing the rounding behavior of negative values can lead to severe bitstream inflation and code distortion.
* **Invalid Bitstream**: Verify `rst_n` was correctly asserted before transmitting data.

