

# JSON Question-Answer Validator & Translator

This project validates, corrects, and translates **JSON-based Question-Answer datasets** using the OpenAI API. It supports both a **web interface (Streamlit)** and a **command-line tool**.

---

## 📂 Project Structure

* **`app.py`** → Streamlit web app with UI for JSON/ZIP uploads, validation, correction, translation, and downloads.
* **`main.py`** → Command-line script for single-file JSON processing.
* **`requirements.txt`** → Python dependencies.
* **`.env`** → Stores your OpenAI API key (must be created by you).

---

## ⚙️ How It Works

### 🔹 Streamlit App (`app.py`)

* Upload `.json` or `.zip` files.
* Validate and auto-correct JSON records.
* Translate records into English.
* Preview results and download corrected files (individually or as a ZIP).
* Handles API quota issues gracefully with session reset options.

### 🔹 CLI Tool (`main.py`)

* Processes one JSON file via terminal input.
* Validates, corrects, translates, and saves outputs as:

  * `corrected.json` (corrected)
  * `corrected_en.json` (translated)
* Prints a record summary.

---

## 📦 Installation

```bash
git clone <your-repo-url>
cd <your-repo-folder>
pip install -r requirements.txt
```

> Requires **Python 3.8+**.

---

## 🔑 API Key Setup

1. Create a `.env` file in the project root.
2. Add your OpenAI key:

   ```
   OPENAI_API_KEY=your_api_key_here
   ```

---

## ▶️ Running the App

### 1. Run the Streamlit Web App

```bash
streamlit run app.py
```

* Opens in your browser (`http://localhost:8501`).
* Upload `.json` or `.zip` files.
* Click **Start Processing All**.
* Download corrected & translated files.

### 2. Run the CLI Tool

```bash
python main.py
```

* Enter path to your JSON file when prompted.
* Outputs saved as `corrected.json` and `corrected_en.json`.

---

## 🌐 Deploying Streamlit App

To make the Streamlit app accessible beyond your local machine:

### Option A – Using **Streamlit Cloud**

1. Push your project to GitHub.
2. Go to [https://streamlit.io/cloud](https://streamlit.io/cloud).
3. Sign in → Deploy a new app → Connect to your GitHub repo.
4. Set environment variable `OPENAI_API_KEY` in Streamlit Cloud settings.
5. The app will be live at a public URL.

### Option B – Using **ngrok** (for quick sharing)

1. Install ngrok:

   ```bash
   pip install pyngrok
   ```
2. Run the app:

   ```bash
   streamlit run app.py
   ```
3. In another terminal:

   ```bash
   ngrok http 8501
   ```
4. Share the public ngrok URL.

### Option C – On a **Server / VM**

1. Install Python and dependencies on the server.
2. Run:

   ```bash
   streamlit run app.py --server.port 80 --server.address 0.0.0.0
   ```
3. Access via the server’s IP/domain.

---

## 📌 Dependencies

* `streamlit` – Web interface
* `requests` – HTTP client
* `openai==0.28.0` – OpenAI API SDK
* `python-dotenv` – Load `.env` file
* `json5` – JSON parsing

---

⚠️ **Note**: If API quota is exceeded, the app will stop processing but keep partial results available for download.

---

👉 Now you have:

* **Project explanation**
* **Run instructions**
* **Deployment guide (Cloud / ngrok / Server)**

