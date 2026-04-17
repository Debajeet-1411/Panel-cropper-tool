import os
import io
import json
import threading
from flask import Flask, render_template, request, jsonify, send_from_directory, send_file
from flask_socketio import SocketIO
from ultralytics import YOLO
from pdf2image import convert_from_bytes
import zipfile
from PIL import Image
import uuid

# Increase PIL's maximum image pixel limit to handle large PDFs
# Default is ~178 million pixels, but high-resolution PDFs can exceed this
Image.MAX_IMAGE_PIXELS = None  # Disable the limit, or set to a specific value like 500000000

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

PROJECTS_FOLDER = 'static/projects'
os.makedirs(PROJECTS_FOLDER, exist_ok=True)

model = None

def get_model():
    global model
    if model is None:
        print("Loading YOLO model...")
        model = YOLO('best.pt')
        print("Model loaded!")
    return model

projects = {}

def get_project_paths(project_id):
    base = os.path.join(PROJECTS_FOLDER, project_id)
    return {
        'base': base,
        'images': os.path.join(base, 'images'),
        'cropped': os.path.join(base, 'cropped'),
        'detections_file': os.path.join(base, 'detections.json')
    }

def save_project_data(project_id):
    paths = get_project_paths(project_id)
    if project_id in projects:
        with open(paths['detections_file'], 'w') as f:
            json.dump(projects[project_id], f, indent=2)

def load_project_data(project_id):
    paths = get_project_paths(project_id)
    if os.path.exists(paths['detections_file']):
        with open(paths['detections_file'], 'r') as f:
            return json.load(f)
    return None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/projects')
def list_projects():
    """List all existing projects"""
    project_list = []
    if os.path.exists(PROJECTS_FOLDER):
        for pid in os.listdir(PROJECTS_FOLDER):
            proj_path = os.path.join(PROJECTS_FOLDER, pid)
            if os.path.isdir(proj_path):
                det_file = os.path.join(proj_path, 'detections.json')
                if os.path.exists(det_file):
                    try:
                        with open(det_file, 'r') as f:
                            data = json.load(f)
                        page_count = len(data.get('pages', []))
                        detected = data.get('detected', False)
                        name = data.get('name', pid[:8])  # Use custom name or first 8 chars of ID
                        project_list.append({
                            'id': pid,
                            'name': name,
                            'page_count': page_count,
                            'detected': detected
                        })
                    except:
                        pass
    return jsonify(project_list)

@app.route('/delete_project/<project_id>', methods=['DELETE'])
def delete_project(project_id):
    """Permanently delete a project and all its files"""
    import shutil
    
    paths = get_project_paths(project_id)
    
    # Remove from in-memory dict
    if project_id in projects:
        del projects[project_id]
    
    # Remove project folder
    if os.path.exists(paths['base']):
        try:
            shutil.rmtree(paths['base'])
            return jsonify({'success': True, 'message': 'Project deleted'})
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    return jsonify({'error': 'Project not found'}), 404

@app.route('/rename_project', methods=['POST'])
def rename_project():
    """Rename a project (update display name)"""
    data = request.json
    project_id = data.get('project_id')
    new_name = data.get('name', '').strip()
    
    if not project_id or not new_name:
        return jsonify({'error': 'Project ID and name required'}), 400
    
    # Load project data
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404
    
    # Update name in project data
    projects[project_id]['name'] = new_name
    save_project_data(project_id)
    
    return jsonify({'success': True, 'name': new_name})

@app.route('/load_project/<project_id>')
def load_project(project_id):
    """Load a specific project"""
    data = load_project_data(project_id)
    if data:
        projects[project_id] = data
        return jsonify({
            'project_id': project_id,
            'name': data.get('name', project_id[:8]),
            'pages': data.get('pages', []),
            'page_count': len(data.get('pages', [])),
            'detected': data.get('detected', False)
        })
    return jsonify({'error': 'Project not found'}), 404

@app.route('/upload', methods=['POST'])
def upload():
    project_id = str(uuid.uuid4())
    paths = get_project_paths(project_id)
    os.makedirs(paths['images'], exist_ok=True)
    os.makedirs(paths['cropped'], exist_ok=True)
    
    pages = []
    
    def save_img(img, filename):
        safe_name = os.path.basename(filename.replace('\\', '/'))
        base, ext = os.path.splitext(safe_name)
        path = os.path.join(paths['images'], safe_name)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(paths['images'], f"{base}_{counter}{ext}")
            counter += 1
        img.save(path)
        rel_path = os.path.relpath(path, 'static').replace('\\', '/')
        pages.append(rel_path)
        return safe_name

    if 'file' in request.files:
        file = request.files['file']
        filename = file.filename
        
        if filename.lower().endswith('.pdf'):
            print(f'Processing PDF: {filename}')
            images = convert_from_bytes(file.read())
            for i, img in enumerate(images):
                save_img(img, f'page_{i:03d}.jpg')
        
        elif filename.lower().endswith('.zip'):
            print(f'Processing ZIP: {filename}')
            with zipfile.ZipFile(io.BytesIO(file.read())) as z:
                for f in sorted(z.namelist()):
                    if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')):
                        if not f.startswith('__MACOSX'):
                            img_data = z.read(f)
                            img = Image.open(io.BytesIO(img_data))
                            save_img(img, os.path.basename(f))
        
        elif filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')):
            img = Image.open(file.stream)
            save_img(img, filename)

    elif request.files.getlist('files'):
        files = request.files.getlist('files')
        for file in sorted(files, key=lambda x: x.filename):
            if file.filename:
                safe_filename = os.path.basename(file.filename.replace('\\', '/'))
                if safe_filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')):
                    try:
                        img = Image.open(file.stream)
                        save_img(img, safe_filename)
                    except Exception as e:
                        print(f'Error: {e}')

    projects[project_id] = {
        'pages': pages,
        'detections': {},
        'detected': False
    }
    save_project_data(project_id)
    
    print(f'Project {project_id[:8]} created with {len(pages)} pages')
    
    return jsonify({
        'project_id': project_id,
        'pages': pages,
        'page_count': len(pages)
    })

@app.route('/detect/<project_id>', methods=['POST'])
def detect(project_id):
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404
    
    threading.Thread(target=run_detection, args=(project_id,), daemon=True).start()
    return jsonify({'status': 'started', 'project_id': project_id})

def run_detection(project_id):
    if project_id not in projects:
        return
    
    yolo = get_model()
    pages = projects[project_id]['pages']
    detections = {}
    
    for i, page in enumerate(pages):
        full_path = os.path.join('static', page)
        print(f'[{i+1}/{len(pages)}] Detecting: {os.path.basename(page)}')
        
        try:
            results = yolo(full_path)
            boxes = []
            for result in results:
                for box in result.boxes:
                    xyxy = box.xyxy[0].tolist()
                    boxes.append({
                        'id': str(uuid.uuid4()),
                        'box': [int(x) for x in xyxy],
                        'saved': False
                    })
            detections[page] = boxes
            print(f'  -> {len(boxes)} panels')
        except Exception as e:
            print(f'  Error: {e}')
            detections[page] = []
    
    projects[project_id]['detections'] = detections
    projects[project_id]['detected'] = True
    save_project_data(project_id)
    
    total = sum(len(d) for d in detections.values())
    socketio.emit('detection_done', {
        'project_id': project_id,
        'total_panels': total
    })
    print(f'Detection complete: {total} panels found')

@app.route('/get_detections/<project_id>/<path:page>')
def get_detections(project_id, page):
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
    
    return jsonify(projects.get(project_id, {}).get('detections', {}).get(page, []))

@app.route('/update_panel', methods=['POST'])
def update_panel():
    data = request.json
    project_id = data['project_id']
    page = data['page']
    panel_id = data['panel_id']
    new_box = data['box']
    
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404
    
    if page in projects[project_id].get('detections', {}):
        for panel in projects[project_id]['detections'][page]:
            if panel['id'] == panel_id:
                panel['box'] = [int(x) for x in new_box]
                panel['saved'] = True
                break
        save_project_data(project_id)
    
    return jsonify({'success': True})

@app.route('/add_panel', methods=['POST'])
def add_panel():
    data = request.json
    project_id = data['project_id']
    page = data['page']
    box = data['box']
    
    if project_id not in projects:
        return jsonify({'error': 'Project not found'}), 404
    
    new_panel = {
        'id': str(uuid.uuid4()),
        'box': [int(x) for x in box],
        'saved': False
    }
    
    if page not in projects[project_id]['detections']:
        projects[project_id]['detections'][page] = []
    
    projects[project_id]['detections'][page].append(new_panel)
    save_project_data(project_id)
    
    return jsonify({'success': True, 'panel': new_panel})

@app.route('/delete_panel', methods=['POST'])
def delete_panel():
    data = request.json
    project_id = data['project_id']
    page = data['page']
    panel_id = data['panel_id']
    
    if project_id not in projects:
        return jsonify({'error': 'Project not found'}), 404
    
    if page in projects[project_id].get('detections', {}):
        projects[project_id]['detections'][page] = [
            p for p in projects[project_id]['detections'][page] if p['id'] != panel_id
        ]
        save_project_data(project_id)
    
    return jsonify({'success': True})

@app.route('/reorder_panels', methods=['POST'])
def reorder_panels():
    """Reorder panels based on new order from drag-and-drop"""
    data = request.json
    project_id = data.get('project_id')
    page = data.get('page')
    panel_ids = data.get('panel_ids', [])
    
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404
    
    if page in projects[project_id].get('detections', {}):
        current_panels = {p['id']: p for p in projects[project_id]['detections'][page]}
        # Reorder based on panel_ids order
        reordered = [current_panels[pid] for pid in panel_ids if pid in current_panels]
        projects[project_id]['detections'][page] = reordered
        save_project_data(project_id)
    
    return jsonify({'success': True})

@app.route('/refine_detections/<project_id>', methods=['POST'])
def refine_detections(project_id):
    """Sort panels in manga reading order (top-to-bottom, right-to-left) and merge aligned panels."""
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404

    detections = projects[project_id].get('detections', {})
    total_merged = 0
    total_sorted = 0

    for page, panels in detections.items():
        if not panels or len(panels) < 2:
            continue

        # Get image dimensions for relative tolerance
        img_path = os.path.join('static', page)
        try:
            img = Image.open(img_path)
            img_w, img_h = img.size
            img.close()
        except Exception:
            img_w, img_h = 2000, 3000  # fallback

        # --- MERGE PHASE ---
        # Two separate passes: horizontal first, then vertical.
        # Guards prevent cascading (e.g. full-width panels merging vertically).

        # Pass 1: Horizontal merge (side-by-side panels in the same row)
        h_merged = True
        while h_merged:
            h_merged = False
            new_panels = list(panels)
            i = 0
            while i < len(new_panels):
                j = i + 1
                while j < len(new_panels):
                    a = new_panels[i]
                    b = new_panels[j]
                    ax1, ay1, ax2, ay2 = a['box']
                    bx1, by1, bx2, by2 = b['box']

                    a_h = ay2 - ay1
                    b_h = by2 - by1
                    a_w = ax2 - ax1
                    b_w = bx2 - bx1

                    # Only merge if BOTH panels are narrow (< 60% of image width)
                    # This prevents already-wide panels from absorbing more
                    if a_w > img_w * 0.6 or b_w > img_w * 0.6:
                        j += 1
                        continue

                    # Heights must be very similar (within 8% of smaller)
                    h_tol = min(a_h, b_h) * 0.08
                    same_row = (abs(ay1 - by1) < h_tol and abs(ay2 - by2) < h_tol)

                    if same_row:
                        # Adjacent or overlapping horizontally (gap < 3% of image width)
                        gap = max(0, max(ax1, bx1) - min(ax2, bx2))
                        if gap < img_w * 0.03:
                            new_box = [
                                min(ax1, bx1), min(ay1, by1),
                                max(ax2, bx2), max(ay2, by2)
                            ]
                            new_panels[i] = {
                                'id': a['id'],
                                'box': new_box,
                                'saved': False
                            }
                            new_panels.pop(j)
                            h_merged = True
                            total_merged += 1
                            continue
                    j += 1
                i += 1
            panels = new_panels

        # Pass 2: Vertical merge (stacked panels in the same column)
        v_merged = True
        while v_merged:
            v_merged = False
            new_panels = list(panels)
            i = 0
            while i < len(new_panels):
                j = i + 1
                while j < len(new_panels):
                    a = new_panels[i]
                    b = new_panels[j]
                    ax1, ay1, ax2, ay2 = a['box']
                    bx1, by1, bx2, by2 = b['box']

                    a_h = ay2 - ay1
                    b_h = by2 - by1
                    a_w = ax2 - ax1
                    b_w = bx2 - bx1

                    # Only merge if BOTH panels are short (< 60% of image height)
                    if a_h > img_h * 0.6 or b_h > img_h * 0.6:
                        j += 1
                        continue

                    # Widths must be very similar (within 8% of smaller)
                    v_tol = min(a_w, b_w) * 0.08
                    same_col = (abs(ax1 - bx1) < v_tol and abs(ax2 - bx2) < v_tol)

                    if same_col:
                        # Adjacent or overlapping vertically (gap < 3% of image height)
                        gap = max(0, max(ay1, by1) - min(ay2, by2))
                        if gap < img_h * 0.03:
                            new_box = [
                                min(ax1, bx1), min(ay1, by1),
                                max(ax2, bx2), max(ay2, by2)
                            ]
                            new_panels[i] = {
                                'id': a['id'],
                                'box': new_box,
                                'saved': False
                            }
                            new_panels.pop(j)
                            v_merged = True
                            total_merged += 1
                            continue
                    j += 1
                i += 1
            panels = new_panels

        # --- SORT PHASE ---
        # Manga reading order: top-to-bottom, right-to-left within each row
        # Group panels into rows based on vertical overlap
        row_tol = img_h * 0.03  # 3% of image height for row grouping

        # Sort by vertical center first
        panels_with_center = [(p, (p['box'][1] + p['box'][3]) / 2) for p in panels]
        panels_with_center.sort(key=lambda x: x[1])

        rows = []
        current_row = [panels_with_center[0]]
        for k in range(1, len(panels_with_center)):
            p, cy = panels_with_center[k]
            _, prev_cy = current_row[-1]
            # Check if this panel is in the same row (vertical centers close enough)
            row_top = min(item[0]['box'][1] for item in current_row)
            row_bottom = max(item[0]['box'][3] for item in current_row)
            p_top = p['box'][1]
            p_bottom = p['box'][3]
            # Panels overlap vertically significantly, or centers are close
            overlap = min(row_bottom, p_bottom) - max(row_top, p_top)
            min_height = min(row_bottom - row_top, p_bottom - p_top)
            if min_height > 0 and overlap / min_height > 0.5:
                current_row.append((p, cy))
            else:
                rows.append(current_row)
                current_row = [(p, cy)]
        rows.append(current_row)

        # Sort each row right-to-left (manga order), then flatten
        sorted_panels = []
        for row in rows:
            # Sort by x-center descending (right to left for manga)
            row.sort(key=lambda x: (x[0]['box'][0] + x[0]['box'][2]) / 2, reverse=True)
            sorted_panels.extend([item[0] for item in row])

        detections[page] = sorted_panels
        total_sorted += len(sorted_panels)

    projects[project_id]['detections'] = detections
    save_project_data(project_id)

    return jsonify({
        'success': True,
        'merged': total_merged,
        'total_panels': total_sorted
    })


@app.route('/export/<project_id>', methods=['POST'])
def export_panels(project_id):
    if project_id not in projects:
        loaded = load_project_data(project_id)
        if loaded:
            projects[project_id] = loaded
        else:
            return jsonify({'error': 'Project not found'}), 404
    
    paths = get_project_paths(project_id)
    zip_buffer = io.BytesIO()
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        panel_count = 0
        
        for page, panels in projects[project_id].get('detections', {}).items():
            if not panels:
                continue
                
            img_path = os.path.join('static', page)
            if not os.path.exists(img_path):
                continue
            
            img = Image.open(img_path)
            page_name = os.path.splitext(os.path.basename(page))[0]
            
            for idx, panel in enumerate(panels):
                box = panel['box']
                try:
                    cropped = img.crop([int(x) for x in box])
                    img_buffer = io.BytesIO()
                    cropped.save(img_buffer, format='JPEG', quality=95)
                    img_buffer.seek(0)
                    filename = f'{page_name}_panel_{idx+1:03d}.jpg'
                    zf.writestr(filename, img_buffer.read())
                    panel_count += 1
                except Exception as e:
                    print(f'Error cropping panel: {e}')
    
    zip_buffer.seek(0)
    
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'panels_{project_id[:8]}.zip'
    )

if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000, use_reloader=False)
