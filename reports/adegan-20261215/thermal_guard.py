"""Pause between demo frames when the laptop GPU reaches its thermal limit."""
import bpy

def install_guard():
    import json
    from pathlib import Path
    import subprocess
    import sys
    import time
    args = sys.argv[sys.argv.index('--') + 1:]
    folder = Path(args[args.index('--folder') + 1])
    state = dict(frames=0, cooling_pauses=0)
    def after_frame(scene):
        state['frames'] += 1
        if state['frames'] % 24:
            return
        def temperature():
            return int(subprocess.check_output(['nvidia-smi', '--query-gpu=temperature.gpu',
                '--format=csv,noheader,nounits'], text=True, timeout=10).strip().splitlines()[0])
        try:
            value = temperature()
            if value >= 86:
                state['cooling_pauses'] += 1
                print('THERMAL_COOLDOWN', value, flush=True)
                for attempt in range(24):
                    time.sleep(5)
                    value = temperature()
                    if value <= 80:
                        break
                else:
                    raise RuntimeError('GPU cooling did not recover; demo render stopped.')
            state.update(gpu_temperature_c=value)
            (folder / 'thermal-progress.json').write_text(json.dumps(state))
        except Exception as error:
            (folder / 'thermal-error.txt').write_text(str(error))
            # An exception in a Blender handler is otherwise merely logged.
            # Stop this task process; completed encoded chunks remain resumable.
            import os
            os._exit(75)
    bpy.app.handlers.render_complete.append(after_frame)

install_guard()
