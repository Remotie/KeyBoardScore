# Multiplayer Piano Key Mapping Configuration

# MIDI Note Numbers Reference:
# C4 = 60
# A3 = 57
# G#3 = 56
# A4 = 69
# G#4 = 68

import mido
import music21
import tkinter as tk
from tkinter import filedialog, messagebox
import os

def get_key_mapping():
    """
    Returns the key mapping dictionary for Multiplayer Piano.
    Structure: { midi_note: key_char }
    
    Updated: Shifted -1 octave based on user feedback.
    """
    mapping = {}

    # 1. Lower White Keys (z ~ /): Starts at A2 (45) [Previously A3]
    lower_white = {
        45: 'z', 47: 'x', 48: 'c', 50: 'v', 52: 'b', 53: 'n', 55: 'm', 57: ',', 59: '.', 60: '/'
    }
    mapping.update(lower_white)

    # 2. Lower Black Keys (a ~ '): Starts at G#2 (44) [Previously G#3]
    lower_black = {
        44: 'a', 46: 's', 49: 'f', 51: 'g', 54: 'j', 56: 'k', 58: 'l', 61: "'"
    }
    mapping.update(lower_black)

    # 3. Upper White Keys (q ~ ]): Starts at A3 (57) [Previously A4]
    upper_white = {
        57: 'q', 59: 'w', 60: 'e', 62: 'r', 64: 't', 65: 'y', 67: 'u', 69: 'i', 71: 'o', 72: 'p', 74: '[', 76: ']'
    }
    mapping.update(upper_white)

    # 4. Upper Black Keys (1 ~ =): Starts at G#3 (56) [Previously G#4]
    # Keys: 1, 2, 4, 5, 7, 8, 9, -, =
    upper_black = {
        56: '1', 58: '2', 61: '4', 63: '5', 66: '7', 68: '8', 70: '9', 73: '-', 75: '='
    }
    mapping.update(upper_black)

    return mapping

class PianoKeyConverter:
    def __init__(self, modifier_formats=None):
        self.base_mapping = get_key_mapping()
        
        # Default formatting configuration
        # User can customize this.
        # Format: "InternalName": ("Prefix", "Suffix")
        if modifier_formats:
            self.modifier_formats = modifier_formats
        else:
            self.modifier_formats = {
                "Normal": ("", ""),
                "Shift":  ("[", "]s"), # Example: [a]s
                "Alt":    ("[", "]a"), # Example: [a]a
                "Caps":   ("[", "]c")  # Example: [a]c
            }

        # Modifiers configuration (semitone_shift, internal_name)
        self.modifiers = [
            (0, "Normal"),
            (12, "Shift"),  # +1 Octave
            (24, "Alt"),    # +2 Octave
            (-12, "Caps")   # -1 Octave
        ]

    def convert_chord(self, midi_notes, global_transpose=0):
        """
        Converts a list of MIDI notes (a chord) to a formatted key string.
        Ensures all notes in the chord use the SAME modifier.
        If not possible, splits the chord into multiple groups and wraps them in brackets [].
        """
        if not midi_notes:
            return ""

        # Helper to check if a set of notes can be played with a specific modifier
        def get_keys_for_modifier(notes, mod_shift):
            keys = []
            for note in notes:
                target_base = note - global_transpose - mod_shift
                if target_base in self.base_mapping:
                    keys.append(self.base_mapping[target_base])
                else:
                    return None 
            return keys

        priority_modifiers = [
            (0, "Normal"),
            (12, "Shift"),
            (-12, "Caps"),
            (24, "Alt")
        ]

        def solve(notes):
            unique_notes = sorted(list(set(notes)))
            if not unique_notes:
                return []

            # 1. Try single modifier for all notes
            for mod_shift, mod_name in priority_modifiers:
                keys = get_keys_for_modifier(unique_notes, mod_shift)
                if keys:
                    prefix, suffix = self.modifier_formats.get(mod_name, ("", ""))
                    # Return list of tuples: (min_note, string)
                    return [(unique_notes[0], f"{prefix}{''.join(keys)}{suffix}")]

            # 2. Split (Greedy)
            best_mod = None
            best_covered_notes = []
            best_keys = []
            
            for mod_shift, mod_name in priority_modifiers:
                current_covered = []
                current_keys = []
                for note in unique_notes:
                    target_base = note - global_transpose - mod_shift
                    if target_base in self.base_mapping:
                        current_covered.append(note)
                        current_keys.append(self.base_mapping[target_base])
                
                if len(current_covered) > len(best_covered_notes):
                    best_covered_notes = current_covered
                    best_keys = current_keys
                    best_mod = mod_name

            if best_mod and best_covered_notes:
                prefix, suffix = self.modifier_formats.get(best_mod, ("", ""))
                current_group_str = f"{prefix}{''.join(best_keys)}{suffix}"
                
                # Track min note for sorting
                min_note = min(best_covered_notes)
                
                remaining_notes = [n for n in unique_notes if n not in best_covered_notes]
                return [(min_note, current_group_str)] + solve(remaining_notes)
            
            return []

        groups_with_pitch = solve(midi_notes)
        
        if not groups_with_pitch:
            return ""
            
        # Sort groups by pitch (lowest note first)
        groups_with_pitch.sort(key=lambda x: x[0])
        
        parts = [x[1] for x in groups_with_pitch]
        
        if len(parts) == 1:
            return parts[0]
        else:
            # Multiple groups needed -> Wrap in quotes
            return f"'{' '.join(parts)}'"

def generate_sheet(midi_path, converter, global_transpose=0):
    """
    Generates a keyboard sheet string from a MIDI file.
    Adds newlines for each measure.
    """
    try:
        mid = mido.MidiFile(midi_path)
    except FileNotFoundError:
        return "Error: MIDI file not found."

    # 1. Collect all events with absolute ticks
    all_events = []
    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            all_events.append((abs_tick, msg))
    
    # 2. Sort events by absolute tick
    all_events.sort(key=lambda x: x[0])

    # 3. Process events
    result_parts = []
    
    # Measure tracking
    ticks_per_beat = mid.ticks_per_beat
    current_ts_num = 4
    current_ts_den = 4
    
    # Calculate initial ticks per measure
    # Formula: ticks_per_beat * (4 / denominator) * numerator
    ticks_per_measure = ticks_per_beat * (4 / current_ts_den) * current_ts_num
    
    measure_cursor = 0 # Start of the current measure in ticks
    
    # Grouping logic
    current_tick_group = -1
    current_chord_notes = []
    
    # Threshold for grouping simultaneous notes (in ticks)
    # Relaxed threshold to handle humanized MIDI or slight offsets
    # 1/16th of a beat is usually a safe window for chords (e.g. 30 ticks at 480 PPQ)
    chord_threshold_ticks = ticks_per_beat / 16

    def flush_chord(notes, tick):
        if not notes:
            return ""
        return converter.convert_chord(notes, global_transpose)

    # We need to iterate and handle measure boundaries
    # To do this cleanly, we process the previous group when we move to a new time
    
    last_processed_tick = 0
    
    for abs_tick, msg in all_events:
        
        # Check if we moved past the threshold for the current chord group
        if current_tick_group != -1 and abs_tick > current_tick_group + chord_threshold_ticks:
            # Flush current chord
            chord_str = flush_chord(current_chord_notes, current_tick_group)
            if chord_str:
                result_parts.append(chord_str)
                # Add space after chord
                result_parts.append(" ")
            
            current_chord_notes = []
            current_tick_group = -1
            
        # Handle Measure Boundaries (Newlines)
        # We check if the current event has crossed into a new measure(s)
        # We do this BEFORE processing the note, so the note appears in the new measure line
        
        # If this is the first note, we might need to skip initial empty measures or just print newlines?
        # We align measure_cursor to the measure containing the current tick if we want to skip empty starts,
        # but usually we want to preserve silence.
        
        while abs_tick >= measure_cursor + ticks_per_measure:
            measure_cursor += ticks_per_measure
            result_parts.append("\n")
            
        # Handle Time Signature Changes
        if msg.type == 'time_signature':
            current_ts_num = msg.numerator
            current_ts_den = msg.denominator
            ticks_per_measure = ticks_per_beat * (4 / current_ts_den) * current_ts_num
            
        # Handle Note On
        if msg.type == 'note_on' and msg.velocity > 0:
            if current_tick_group == -1:
                current_tick_group = abs_tick
            
            current_chord_notes.append(msg.note)
            
    # Flush final chord
    if current_chord_notes:
        chord_str = flush_chord(current_chord_notes, current_tick_group)
        if chord_str:
            result_parts.append(chord_str)

    # Join and clean up
    # The result_parts list contains strings like "chord", " ", "\n"
    # We want to avoid trailing spaces before newlines
    
    full_text = "".join(result_parts)
    
    # Post-processing to clean up spaces around newlines
    lines = full_text.split('\n')
    cleaned_lines = [line.strip() for line in lines]
    return "\n".join(cleaned_lines)

def generate_sheet_from_xml(xml_path, converter, global_transpose=0):
    """
    Generates a keyboard sheet string from a MusicXML file.
    Uses music21 to parse and chordify the score.
    """
    try:
        score = music21.converter.parse(xml_path)
    except Exception as e:
        return f"Error parsing XML: {e}"

    # Collapse all parts into chords (merges Left/Right hands)
    chordified_score = score.chordify()
    
    result_parts = []
    
    # Iterate through measures
    # music21 measures are 1-indexed usually
    for measure in chordified_score.getElementsByClass('Measure'):
        measure_notes = []
        
        # Iterate through notes/chords in the measure
        for element in measure.flatten().notesAndRests:
            if element.isRest:
                continue
            
            midi_notes = []
            if element.isChord:
                # Check each note in the chord for ties
                for note in element.notes:
                    # If it's a tied note (continue or stop), skip it
                    if note.tie and note.tie.type in ['continue', 'stop']:
                        continue
                    midi_notes.append(note.pitch.midi)
            elif element.isNote:
                # Check for tie
                if element.tie and element.tie.type in ['continue', 'stop']:
                    continue
                midi_notes.append(element.pitch.midi)
            
            if midi_notes:
                chord_str = converter.convert_chord(midi_notes, global_transpose)
                if chord_str:
                    measure_notes.append(chord_str)
        
        if measure_notes:
            result_parts.append(" ".join(measure_notes))
        
        # Add newline after each measure
        result_parts.append("\n")
        
    return "".join(result_parts).strip()

class PianoGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Piano Sheet Generator")
        self.root.geometry("500x250")
        
        # File Selection
        self.file_frame = tk.Frame(root)
        self.file_frame.pack(pady=20)
        
        self.file_label = tk.Label(self.file_frame, text="No file selected", width=40, anchor="w", relief="sunken")
        self.file_label.pack(side=tk.LEFT, padx=10)
        
        self.browse_btn = tk.Button(self.file_frame, text="Browse", command=self.browse_file)
        self.browse_btn.pack(side=tk.LEFT)
        
        self.file_path = None
        
        # Transpose
        self.trans_frame = tk.Frame(root)
        self.trans_frame.pack(pady=10)
        
        tk.Label(self.trans_frame, text="Transpose:").pack(side=tk.LEFT)
        self.trans_entry = tk.Entry(self.trans_frame, width=5)
        self.trans_entry.insert(0, "0")
        self.trans_entry.pack(side=tk.LEFT, padx=5)
        
        # Generate Button
        self.gen_btn = tk.Button(root, text="Generate Sheet", command=self.generate, state=tk.DISABLED, height=2, width=20)
        self.gen_btn.pack(pady=20)
        
        # Status
        self.status_label = tk.Label(root, text="Ready")
        self.status_label.pack()
        
        # Converter
        my_formats = {
            "Normal": ("", ""),
            "Shift":  ("(", ")s"), 
            "Alt":    ("(", ")a"), 
            "Caps":   ("(", ")c")  
        }
        self.converter = PianoKeyConverter(modifier_formats=my_formats)

    def browse_file(self):
        filename = filedialog.askopenfilename(
            filetypes=[("Music Files", "*.mid *.midi *.xml *.mxl *.musicxml"), ("All Files", "*.*")]
        )
        if filename:
            self.file_path = filename
            self.file_label.config(text=os.path.basename(filename))
            self.gen_btn.config(state=tk.NORMAL)
            self.status_label.config(text="Ready", fg="black")

    def generate(self):
        if not self.file_path:
            return
            
        try:
            transpose = int(self.trans_entry.get())
        except ValueError:
            messagebox.showerror("Error", "Transpose must be an integer")
            return
            
        self.status_label.config(text="Processing...", fg="blue")
        self.root.update()
        
        try:
            ext = os.path.splitext(self.file_path)[1].lower()
            sheet = ""
            
            if ext in ['.mid', '.midi']:
                sheet = generate_sheet(self.file_path, self.converter, global_transpose=transpose)
            elif ext in ['.xml', '.mxl', '.musicxml']:
                sheet = generate_sheet_from_xml(self.file_path, self.converter, global_transpose=transpose)
            else:
                sheet = generate_sheet(self.file_path, self.converter, global_transpose=transpose)
                
            # Save
            base_name = os.path.splitext(os.path.basename(self.file_path))[0]
            output_dir = "maps"
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)
                
            output_path = os.path.join(output_dir, f"{base_name}.txt")
            
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(sheet)
                
            self.status_label.config(text=f"Saved to: {output_path}", fg="green")
            messagebox.showinfo("Success", f"Sheet saved to:\n{output_path}")
            
        except Exception as e:
            self.status_label.config(text=f"Error: {str(e)}", fg="red")
            messagebox.showerror("Error", str(e))

def main():
    root = tk.Tk()
    app = PianoGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()




# sheets/pavane.mxl
# sheets/TheEntertainer.mxl