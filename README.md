# 🎨 Manga Panel Cropper

A powerful web-based tool for automatically detecting and cropping panels from manga/comic pages using YOLO AI object detection.

![Panel Cropper Interface](https://img.shields.io/badge/Python-3.8+-blue.svg) ![Flask](https://img.shields.io/badge/Flask-2.0+-green.svg) ![License](https://img.shields.io/badge/License-MIT-yellow.svg)

## ✨ Features

- **AI-Powered Detection** - Uses YOLO model to automatically detect manga panels
- **Manual Panel Editing** - Draw, resize, move, and delete panels manually
- **Batch Processing** - Upload multiple images, PDFs, or ZIP files
- **Real-time Preview** - See panels highlighted on canvas with zoom controls
- **Project Management** - Save, load, rename, and delete projects
- **Bulk Export** - Export all cropped panels as a ZIP file
- **Thumbnail Navigation** - Visual page thumbnails in sidebar
- **Interactive Highlighting** - Hover sync between canvas and panel list

## 📋 Requirements

- Python 3.8 or higher
- pip (Python package manager)

## 🚀 Installation

### 1. Clone the repository

```bash
git clone https://github.com/yourusername/panel-cropper.git
cd panel-cropper
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install flask flask-socketio ultralytics pdf2image pillow
```

### 4. Install Poppler (required for PDF support)

**Windows:**
- Download from [Poppler for Windows](https://github.com/oschwartz10612/poppler-windows/releases)
- Extract and add the `bin` folder to your PATH

**macOS:**
```bash
brew install poppler
```

**Linux:**
```bash
sudo apt-get install poppler-utils
```

### 5. Download YOLO model

Place your trained `best.pt` YOLO model file in the project root directory.

> **Note:** You need a YOLO model trained for manga panel detection. You can train your own or use a pre-trained model.

## 🎯 Usage

### Starting the Server

```bash
python app.py
```

The application will start at `http://127.0.0.1:5000`

### Basic Workflow

1. **Upload Images**
   - Click "Choose Files" to select images, PDF, or ZIP
   - Or select a folder using the folder input
   - Click "📤 Upload" to upload files

2. **Detect Panels**
   - Click "🔍 Detect" to run AI detection on all pages
   - Wait for detection to complete

3. **Edit Panels**
   - Click on a page thumbnail to view it
   - Hover over panels to highlight them
   - Drag corners/edges to resize panels
   - Click "➕ New Panel" to draw custom panels
   - Delete unwanted panels using the 🗑️ button

4. **Export Panels**
   - Click "📦 Export ZIP" to download all cropped panels

### Keyboard & Mouse Controls

| Action | Control |
|--------|---------|
| Zoom In/Out | `Ctrl + Scroll` |
| Pan/Scroll | Regular scroll |
| Draw Panel | Click "New Panel", then drag on canvas |
| Select Panel | Click on panel |
| Resize Panel | Drag corners or edges |
| Delete Panel | Click 🗑️ in panel list |

### Project Management

- **Rename Project**: Click on project name in toolbar, type new name, press Enter
- **Load Project**: Click "📂 Load Project" to see saved projects
- **Delete Project**: Click 🗑️ next to project in load dialog (confirms before deleting)

## 📁 Project Structure

```
panel-cropper/
├── app.py              # Flask backend server
├── best.pt             # YOLO model weights (not included)
├── templates/
│   └── index.html      # Main frontend interface
├── static/
│   ├── style.css       # Application styles
│   └── projects/       # Saved project data (auto-generated)
└── README.md
```

## 🔧 Configuration

Edit `app.py` to change:

- **Port**: Default is `5000`
- **Projects Folder**: Default is `static/projects`

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is licensed under the MIT License.

## 🙏 Acknowledgments

- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) for object detection
- [Fabric.js](http://fabricjs.com/) for canvas manipulation
- [Flask](https://flask.palletsprojects.com/) for the web framework
