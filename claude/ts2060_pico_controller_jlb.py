"""
TS2060 Raspberry Pico Controller - Updated Version
MicroPython script for interfacing with Efinix T20 FPGA expansion unit
Based on updated functional specification (June 2025)
"""


import machine
import utime, time
import os
from machine import Pin, SPI, I2C, UART

class TS2060Controller:
    def __init__(self):
        """Initialize the TS2060 controller with all GPIO assignments"""
        
        # WiFi Module (UART 0)
        self.wifi_uart = UART(0, baudrate=115200, tx=Pin(0), rx=Pin(1))
        
        # RTC Module (I2C 0)
        self.rtc_i2c = I2C(0, scl=Pin(5), sda=Pin(4), freq=400000)
        
        # SD Card Interface (SPI 1)
        self.sd_spi = SPI(1, 
                         baudrate=1000000,
                         polarity=0, 
                         phase=0,
                         sck=Pin(10),
                         mosi=Pin(11),
                         miso=Pin(12))
        self.sd_cs = Pin(13, Pin.OUT, value=1)  # CS high when idle
        
        # FPGA Configuration (SPI 0)
        self.fpga_config_spi = SPI(0,
                                  baudrate=1000000,
                                  polarity=0,
                                  phase=0,
                                  sck=Pin(18),
                                  mosi=Pin(19),
                                  miso=None)  # MISO unused for config
        self.fpga_config_cs = Pin(17, Pin.OUT, value=0)      # Start low
        self.fpga_config_start = Pin(20, Pin.OUT, value=1)   # Start high
        self.fpga_config_done = Pin(21, Pin.IN)              # Input
        
        # FPGA Command Channel (SPI 0 shared)
        self.fpga_cmd_cs = Pin(40, Pin.OUT, value=1)         # CS high when idle
        self.fpga_cmd_miso = Pin(16, Pin.IN)                 # Command response
        self.fpga_available = Pin(44, Pin.IN)                # FPGA ready signal
        self.memory_rd_wr = Pin(43, Pin.OUT, value=1)        # Memory RD/nWR high
        
        # FPGA Command Lines
        self.iorq = Pin(41, Pin.IN)
        self.io_rd_wr = Pin(42, Pin.IN)
        self.cmd8 = Pin(47, Pin.IN)  # Updated: now Pico Busy status
        self.cmd9 = Pin(2, Pin.IN)
        self.cmd10 = Pin(3, Pin.IN)
        
        # Pico Status Output - GPIO47 is now Pico Busy (bit 7 of status register)
        self.pico_busy = Pin(47, Pin.OUT, value=0)           # Busy status output
        
        # Reset Signals
        self.reset_drive = Pin(45, Pin.IN)                   # Tristate input initially
        self.fpga_reset = Pin(46, Pin.OUT, value=1)          # FPGA reset
        
        # SRAM Bank Address Bits (A8-A12) - Start as inputs
        self.sram_bank_pins = {
            'A8': Pin(7, Pin.IN),
            'A9': Pin(8, Pin.IN),
            'A10': Pin(9, Pin.IN),
            'A11': Pin(14, Pin.IN),
            'A12': Pin(15, Pin.IN)
        }
        
        # SRAM Page Address Bits (A0-A7) - Start as inputs  
        self.sram_page_pins = {
            'A0': Pin(22, Pin.IN),
            'A1': Pin(23, Pin.IN),
            'A2': Pin(24, Pin.IN),
            'A3': Pin(25, Pin.IN),
            'A4': Pin(26, Pin.IN),
            'A5': Pin(27, Pin.IN),
            'A6': Pin(28, Pin.IN),
            'A7': Pin(29, Pin.IN)
        }
        
        # SRAM Data Bits (D0-D7) - Start as inputs
        self.sram_data_pins = {
            'D0': Pin(30, Pin.IN),
            'D1': Pin(31, Pin.IN),
            'D2': Pin(32, Pin.IN),
            'D3': Pin(33, Pin.IN),
            'D4': Pin(34, Pin.IN),
            'D5': Pin(35, Pin.IN),
            'D6': Pin(36, Pin.IN),
            'D7': Pin(37, Pin.IN)
        }
        
        # SRAM Control - corrected pin assignment
        self.sram_nwr = Pin(43, Pin.OUT, value=1)  # Memory write control
        
        print("TS2060 Controller initialized")
    
    def set_pico_busy(self, busy=True):
        """Set Pico busy status (bit 7 of FPGA status register)"""
        self.pico_busy.value(1 if busy else 0)
    
    def reset_fpga(self):
        """Pulse the FPGA reset signal"""
        self.fpga_reset.value(0)
        utime.sleep_us(10)
        self.fpga_reset.value(1)
        print("FPGA reset pulsed")
    
    def reset_ts2068(self):
        """Reset the TS2068 by driving reset line low"""
        self.reset_drive.init(Pin.OUT, value=0)
        utime.sleep_ms(100)  # Hold reset for 100ms
        self.reset_drive.init(Pin.IN)  # Back to tristate
        print("TS2068 reset asserted")
    
    def configure_fpga(self, hex_file_path, max_retries=3, chunk_size=1024):
        """
        Configure FPGA from ASCII hex file (Efinix format)
        Streams data in chunks to avoid memory issues
        Returns True if successful, False otherwise
        """
        print(f"Configuring FPGA from {hex_file_path}")
        
        retries = max_retries       
        while retries > 0:
            try:
                # Step 2-4: Reset FPGA configuration (updated sequence)
                self.fpga_config_cs.value(0)
                self.fpga_config_start.value(0)
                utime.sleep_us(10)
                self.fpga_config_start.value(1)
                
                # Step 6: Stream configuration data in chunks
                bytes_sent = 0
                hex_buffer = ""
                
################# Changes start here #################
                startTime = time.time() 
                with open(hex_file_path, "rb") as binary_file:
                    while chunk := binary_file.read(chunk_size):
                        self.fpga_config_spi.write(chunk)  # Send chunk over SPI
#                        print(f"Sent {len(chunk)} bytes")
                    bytes_sent = binary_file.tell()
                print(f"Sent {bytes_sent} configuration bytes")
                endTime = time.time()
                print(f"Elapsed time: {endTime - startTime} seconds")
################# Changes end here #################
                
                # Step 7: Send at least 100 bits of '1' (13 bytes of 0xFF)
                dummy_data = b'\xFF' * 13
                self.fpga_config_spi.write(dummy_data)
                
                # Step 8: Check if configuration is done
                utime.sleep_ms(10)  # Give FPGA time to process
                if self.fpga_config_done.value():
                    print("FPGA configuration successful")
                    self.fpga_config_cs.value(1)
                    return True
                else:
                    print(f"FPGA configuration failed, retries left: {retries-1}")
                    retries -= 1
                    
            except OSError:
                print(f"Error: Could not open {hex_file_path}")
                self.fpga_config_cs.value(1)
                return False
            except Exception as e:
                print(f"Error during configuration: {e}")
                retries -= 1
        
        # Step 9: Set CS high regardless of success/failure
        self.fpga_config_cs.value(1)
        print("FPGA configuration failed after all retries")
        return False
    
    def wait_fpga_available(self, timeout_ms=1000):
        """Wait for FPGA to become available for commands"""
        start_time = utime.ticks_ms()
        while not self.fpga_available.value():
            if utime.ticks_diff(utime.ticks_ms(), start_time) > timeout_ms:
                print("Timeout waiting for FPGA availability")
                return False
            utime.sleep_ms(1)
        return True
    
    def send_fpga_command(self, command_bytes):
        """
        Send 8-byte command to FPGA
        Returns True if command was sent successfully
        """
        if len(command_bytes) != 8:
            print("Error: Command must be exactly 8 bytes")
            return False
        
        if not self.wait_fpga_available():
            print("FPGA not available for command")
            return False
        
        # Send command
        self.fpga_cmd_cs.value(0)
        self.fpga_config_spi.write(command_bytes)
        self.fpga_cmd_cs.value(1)
        
        # Wait for command completion
        if not self.wait_fpga_available():
            print("FPGA command timeout")
            return False
        
        return True
    
    # FPGA Command Methods
    
    def fpga_nop(self):
        """Send NOP command (0x00)"""
        cmd = bytearray([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_load_sram_bank(self, bank_number):
        """Load SRAM bank number (0x01)"""
        if not 0 <= bank_number <= 127:
            print("Error: Bank number must be 0-127")
            return False
        
        cmd = bytearray([0x01, bank_number, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_sram_bus_control(self, control_bits):
        """
        Control SRAM bus access (0x02)
        control_bits:
        - 0x80: Isolate bus
        - 0x40: Assert SRAM nOE (1 = drive low)
        - 0x20: Assert SRAM nCS (1 = drive low)
        """
        cmd = bytearray([0x02, control_bits, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_sram_read_setup(self, bank_number):
        """Setup FPGA for SRAM reading (0x03)"""
        if not 0 <= bank_number <= 127:
            print("Error: Bank number must be 0-127")
            return False
        
        cmd = bytearray([0x03, bank_number, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_sram_write_setup(self, bank_number):
        """Setup FPGA for SRAM writing (0x04)"""
        if not 0 <= bank_number <= 127:
            print("Error: Bank number must be 0-127")
            return False
        
        cmd = bytearray([0x04, bank_number, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_audio_test(self, control_bits):
        """
        Audio test command (0x05)
        control_bits:
        - 0x80: Select Pico for audio control
        - 0x02: Test tone for LEFT channel
        - 0x04: Test tone for RIGHT channel  
        - 0x06: Test tone for BOTH channels
        - 0x01: Select dual AY mode
        """
        cmd = bytearray([0x05, control_bits, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_text_video_control(self, enable_text_mode=True):
        """Enable/disable text video mode (0x06)"""
        if enable_text_mode:
            cmd = bytearray([0x06, 0x00, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00])
        else:
            cmd = bytearray([0x06, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_text_video_write_char(self, character):
        """Write character to text video screen (0x06)"""
        if isinstance(character, str):
            char_code = ord(character)
        else:
            char_code = character
        
        if not 0 <= char_code <= 255:
            print("Error: Character code must be 0-255")
            return False
        
        cmd = bytearray([0x06, 0x01, char_code, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    def fpga_write_status_register(self, status_value):
        """
        NEW: Write status register command (0x07)
        Only lower 7 bits are written to the register
        """
        status_value &= 0x7F  # Mask to lower 7 bits
        cmd = bytearray([0x07, status_value, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        return self.send_fpga_command(cmd)
    
    # Higher-level memory operations
    
    def set_sram_pins_as_outputs(self):
        """Configure SRAM pins as outputs (use only when bus is isolated!)"""
        for pin_name, pin in self.sram_bank_pins.items():
            pin.init(Pin.OUT)
        for pin_name, pin in self.sram_page_pins.items():
            pin.init(Pin.OUT)
        for pin_name, pin in self.sram_data_pins.items():
            pin.init(Pin.OUT)
    
    def set_sram_pins_as_inputs(self):
        """Configure SRAM pins as inputs (safe default)"""
        for pin_name, pin in self.sram_bank_pins.items():
            pin.init(Pin.IN)
        for pin_name, pin in self.sram_page_pins.items():
            pin.init(Pin.IN)
        for pin_name, pin in self.sram_data_pins.items():
            pin.init(Pin.IN)
    
    def write_sram_address(self, address):
        """Write 13-bit address to SRAM pins (A0-A12)"""
        # A0-A7 (page address)
        for i in range(8):
            pin_name = f'A{i}'
            self.sram_page_pins[pin_name].value((address >> i) & 1)
        
        # A8-A12 (bank address)
        for i in range(5):
            pin_name = f'A{i+8}'
            self.sram_bank_pins[pin_name].value((address >> (i+8)) & 1)
    
    def write_sram_data(self, data_byte):
        """Write data byte to SRAM data pins"""
        for i in range(8):
            pin_name = f'D{i}'
            self.sram_data_pins[pin_name].value((data_byte >> i) & 1)
    
    def read_sram_data(self):
        """Read data byte from SRAM data pins"""
        data = 0
        for i in range(8):
            pin_name = f'D{i}'
            if self.sram_data_pins[pin_name].value():
                data |= (1 << i)
        return data
    
    def pulse_memory_write(self):
        """Pulse the memory write line high then low"""
        self.memory_rd_wr.value(1)
        utime.sleep_us(1)  # Brief high pulse
        self.memory_rd_wr.value(0)
    
    # NEW: FPGA Core Definition File Parser
    
    def parse_core_definition_file(self, def_file_path):
        """
        Parse FPGA core definition file
        Returns dictionary with parsed data or None if error
        """
        try:
            with open(def_file_path, 'r') as f:
                lines = f.readlines()
        except OSError:
            print(f"Error: Could not open {def_file_path}")
            return None
        
        core_def = {
            'fpga_core': None,
            'memory_blocks': 0,
            'memory_defs': []
        }
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            if line.startswith('FPGA_CORE:'):
                core_def['fpga_core'] = line.split(':', 1)[1].strip()
            elif line.startswith('MEMORY_BLOCKS:'):
                try:
                    core_def['memory_blocks'] = int(line.split(':', 1)[1].strip())
                except ValueError:
                    print("Error: Invalid MEMORY_BLOCKS value")
                    return None
            elif line.startswith('MEMORY_DEF:'):
                parts = line.split(':', 1)[1].strip().split(',')
                if len(parts) >= 3:
                    try:
                        mem_def = {
                            'file': parts[0].strip(),
                            'start_addr': int(parts[1].strip(), 0),  # Support hex with 0x prefix
                            'length': int(parts[2].strip())
                        }
                        core_def['memory_defs'].append(mem_def)
                    except ValueError:
                        print(f"Error: Invalid MEMORY_DEF format: {line}")
                        return None
        
        if core_def['fpga_core'] is None:
            print("Error: FPGA_CORE field is required")
            return None
        
        # Limit to 16 memory definitions as per spec
        if len(core_def['memory_defs']) > 16:
            core_def['memory_defs'] = core_def['memory_defs'][:16]
            print("Warning: Limited to first 16 MEMORY_DEF entries")
        
        return core_def
    
    # NEW: SRAM Initialization (Writing)
    
    def write_memory_to_sram(self, mem_def):
        """
        Write memory file to SRAM according to MEMORY_DEF specification
        Returns True if successful, False otherwise
        """
        print(f"Loading {mem_def['file']} to address 0x{mem_def['start_addr']:06X}")
        
        try:
            with open(mem_def['file'], 'rb') as f:
                data = f.read()
        except OSError:
            print(f"Error: Could not open {mem_def['file']}")
            return False
        
        if len(data) != mem_def['length']:
            print(f"Warning: File size {len(data)} != specified length {mem_def['length']}")
            # Use actual file size, but don't exceed specified length
            length = min(len(data), mem_def['length'])
        else:
            length = mem_def['length']
        
        if length == 0:
            print("Nothing to write (length = 0)")
            return True
        
        current_addr = mem_def['start_addr']
        bytes_remaining = length
        data_index = 0
        
        # Ensure memory write line is low initially
        self.memory_rd_wr.value(0)
        
        # Configure SRAM pins as outputs
        self.set_sram_pins_as_outputs()
        
        # Configure to write to the SRAM
        self.fpga_sram_bus_control(0xA0)
        
        try:
            startTime = time.time()
            while bytes_remaining > 0:
                # Step 5: Send SRAM WRITE command with bank from bits 19-13
                bank_number = (current_addr >> 13) & 0x7F
                if not self.fpga_load_sram_bank(bank_number):
                    print(f"Error: Failed to setup SRAM write for bank {bank_number}")
                    return False
                
                # Step 6: Set A12-A8 from bits 12-8 of current address
                hAddr = current_addr >> 8
                self.sram_bank_pins['A8'].value(hAddr & 1)
                hAddr = hAddr >> 1
                self.sram_bank_pins['A9'].value(hAddr & 1)
                hAddr = hAddr >> 1
                self.sram_bank_pins['A10'].value(hAddr & 1)
                hAddr = hAddr >> 1
                self.sram_bank_pins['A11'].value(hAddr & 1)
                hAddr = hAddr >> 1
                self.sram_bank_pins['A12'].value(hAddr & 1)
#                 for i in range(5):
#                     pin_name = f'A{i+8}'
#                     self.sram_bank_pins[pin_name].value((current_addr >> (i+8)) & 1)
                
                
                # Write page (256 bytes or until end)
                page_bytes = min(256 - (current_addr & 0xFF), bytes_remaining)
                
                for _ in range(page_bytes):
                    # Step 7: Output address A7-A0 and data D7-D0
                    lAddr = current_addr & 0xff
                    self.sram_page_pins['A0'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A1'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A2'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A3'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A4'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A5'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A6'].value(lAddr & 1)
                    lAddr = lAddr >> 1
                    self.sram_page_pins['A7'].value(lAddr & 1)
#                     for i in range(8):
#                         pin_name = f'A{i}'
#                         self.sram_page_pins[pin_name].value((current_addr >> i) & 1)
                    
                    wDat = data[data_index]
                    self.sram_data_pins['D0'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D1'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D2'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D3'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D4'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D5'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D6'].value(wDat & 1)
                    wDat = wDat >> 1
                    self.sram_data_pins['D7'].value(wDat & 1)
#                     for i in range(8):
#                         pin_name = f'D{i}'
#                         self.sram_data_pins[pin_name].value((data[data_index] >> i) & 1)
                    

                    # Step 8: Pulse memory write line
                    self.pulse_memory_write()
                    
                    # Step 9: Increment address and decrement count
                    current_addr += 1
                    bytes_remaining -= 1
                    data_index += 1
            
            # Step 12: Release SRAM from Pico control
            self.fpga_sram_bus_control(0x00)
            
            # Set SRAM pins back to inputs
            self.set_sram_pins_as_inputs()
            
            print(f"Successfully wrote {length} bytes to SRAM")
            endTime = time.time()
            print(f"ROM elapsed time: {endTime-startTime}")
            return True
            
        except Exception as e:
            print(f"Error during SRAM write: {e}")
            # Cleanup on error
            self.fpga_sram_bus_control(0x00)
            self.set_sram_pins_as_inputs()
            return False
    
    # NEW: System Startup Procedure
    
    def system_startup(self, def_file_path="/cores/default/default.def"):
        """
        Complete system startup procedure
        Returns True if successful, False otherwise
        """
        print("=== TS2060 System Startup ===")
        
        # Step 1: Ensure proper reset states
        self.reset_drive.init(Pin.OUT, value=0)  # Hold TS2068 in reset
        self.fpga_reset.value(1)                 # FPGA not in reset
        
        # Step 2: Open core definition file
        core_def = self.parse_core_definition_file(def_file_path)
        if core_def is None:
            print("Failed to parse core definition file")
            return False
        
        # Step 3: Configure FPGA
        if not self.configure_fpga(core_def['fpga_core']):
            print("Failed to configure FPGA")
            return False
        
        # Step 4: Initialize SRAM with ROM images
        if core_def['memory_blocks'] > 0:
            successful_loads = 0
            for i, mem_def in enumerate(core_def['memory_defs'][:core_def['memory_blocks']]):
                if self.write_memory_to_sram(mem_def):
                    successful_loads += 1
                else:
                    print(f"Failed to load memory block {i+1}")
            
            print(f"Loaded {successful_loads}/{core_def['memory_blocks']} memory blocks")
        
        # Step 5: Pulse FPGA reset
        self.reset_fpga()
        
        # Step 7: Release TS2068 from reset
        self.reset_drive.init(Pin.IN)  # Back to tristate (release reset)
        
        print("=== System Startup Complete ===")
        return True
    
    # Utility methods
    
    def test_system(self):
        """Basic system test"""
        print("=== TS2060 System Test ===")
        
        # Test FPGA availability
        if self.fpga_available.value():
            print("✓ FPGA is available")
        else:
            print("✗ FPGA not available")
        
        # Test NOP command
        if self.fpga_nop():
            print("✓ FPGA NOP command successful")
        else:
            print("✗ FPGA NOP command failed")
        
        # Test status register write
        if self.fpga_write_status_register(0x55):
            print("✓ Status register write successful")
        else:
            print("✗ Status register write failed")
        
        # Test Pico busy signal
        self.set_pico_busy(True)
        print("✓ Pico busy signal set")
        utime.sleep_ms(100)
        self.set_pico_busy(False)
        print("✓ Pico busy signal cleared")
        
        # Test audio with both channels
        if self.fpga_audio_test(0x86):  # Pico control + both channels
            print("✓ Audio test command sent")
        else:
            print("✗ Audio test command failed")
        
        # Test text video
        if self.fpga_text_video_control(True):
            print("✓ Text video enabled")
            if self.fpga_text_video_write_char('H'):
                print("✓ Character written to screen")
            else:
                print("✗ Character write failed")
        else:
            print("✗ Text video enable failed")
        
        print("=== Test Complete ===")

# Example usage
def main():
    # Initialize the controller
    controller = TS2060Controller()
    
    # Perform full system startup
    if controller.system_startup():
        print("System startup successful!")
        
#         # Run system test
#         controller.test_system()
#         
#         # Example: Write a status message
#         controller.fpga_write_status_register(0x42)  # Custom status
#         controller.set_pico_busy(False)  # Not busy
#         
#         # Example: Enable text mode and write a message
#         if controller.fpga_text_video_control(True):
#             message = "TS2060 Ready!"
#             for char in message:
#                 controller.fpga_text_video_write_char(char)
        
    else:
        print("System startup failed!")
    
    return controller

if __name__ == "__main__":
    ts2060 = main()

