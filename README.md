# Physics-Simulation-Tool

Python-based physics simulation tool to model abstract motion.
<img width="3024" height="1964" alt="image" src="https://github.com/user-attachments/assets/a0b3f985-4e4e-4d20-bfb0-55dfc19946b7" />
<img width="3024" height="1964" alt="image" src="https://github.com/user-attachments/assets/117fdef2-bcb5-477f-ad3b-256e568a61d8" />

## Design

Entity-relationship diagram:

<img width="1050" height="531" alt="image" src="https://github.com/user-attachments/assets/914ee0e5-e654-4b07-a871-fb23fd5047d8" />

Data-flow diagram:

<img width="1050" height="1205" alt="image" src="https://github.com/user-attachments/assets/1ba563fb-4509-413c-a23d-f4c4de3a2fb0" />

Green icons showing entities.
Blue icons showing processes carried out by the entities.
Purple icons showing data stores.

Overview of the program's functionalities in the simulation scene:

<img width="1044" height="1125" alt="image" src="https://github.com/user-attachments/assets/2b411738-2261-4551-a7d1-6b0fff66edf0" />

## Starting the app

The app runs on Windows and Mac. It needs:

- **Python 3.12 or 3.13.** It can't be installed on Python 3.14 yet, because pygame 2.6.1 isn't available for it.
- **MySQL**, which stores accounts, saved projects and answers to questions.

### Windows: first time

1. Install [Python 3.12](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads) and [MySQL Community Server](https://dev.mysql.com/downloads/mysql/). When MySQL asks for a root password, enter `root`, which is what the app expects (see [Database settings](#database-settings) to use another).

2. In PowerShell, download the project and install its packages:

   ```powershell
   git clone https://github.com/MahaWLD/Physics-Simulation-Tool.git
   cd Physics-Simulation-Tool
   py -3.12 -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

3. Open **MySQL Command Line Client** from the Start menu, enter the root password, and create the database:

   ```sql
   CREATE DATABASE simulation_db;
   ```

4. Back in PowerShell, start the app:

   ```powershell
   .venv\Scripts\python main.py
   ```

### Mac: first time

1. Install [Homebrew](https://brew.sh), then use it to install Python and MySQL:

   ```bash
   brew install python@3.12 mysql
   ```

2. Download the project and install its packages:

   ```bash
   git clone https://github.com/MahaWLD/Physics-Simulation-Tool.git
   cd Physics-Simulation-Tool
   python3.12 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

3. Start MySQL and open it. A new Homebrew MySQL has no root password:

   ```bash
   brew services run mysql
   mysql -u root
   ```

4. Set the password the app expects, and create the database:

   ```sql
   ALTER USER 'root'@'localhost' IDENTIFIED BY 'root';
   CREATE DATABASE simulation_db;
   exit
   ```

5. Start the app:

   ```bash
   .venv/bin/python main.py
   ```

### After the first time

Open PowerShell or Terminal in the project folder, then:

| | Windows | Mac |
|---|---|---|
| Start MySQL | It normally starts with Windows | Mac DB start: `brew services run mysql` |
| Start the app | `.venv\Scripts\python main.py` | `.venv/bin/python main.py` |

The app creates its tables, and updates older ones, when it connects. If a new version of the project changes `requirements.txt`, run the `pip install` command again.

### Database settings

To use different details, set any of these environment variables before starting the app:

| Variable | Default |
|---|---|
| `SIM_DB_HOST` | `localhost` |
| `SIM_DB_PORT` | `3306` |
| `SIM_DB_USER` | `root` |
| `SIM_DB_PASSWORD` | `root` |
| `SIM_DB_NAME` | `simulation_db` |

For example, `$env:SIM_DB_PASSWORD = "my password"` in PowerShell, or `export SIM_DB_PASSWORD="my password"` on a Mac. The default password is only suitable for a database on your own computer.

### If it doesn't start

| Message | What to do |
|---|---|
| Can't connect to MySQL server | Start MySQL. On Windows, open the Services app and start the one whose name begins with MySQL. On a Mac, run `brew services run mysql`. |
| Access denied for user 'root' | The password is different. Set `SIM_DB_PASSWORD` to yours. |
| Unknown database 'simulation_db' | Create it with `CREATE DATABASE simulation_db;` as above. |
| No matching distribution found for pygame | The Python version is too new. Delete the `.venv` folder and make it again with Python 3.12. |
| No such file or directory | Start the app from inside the project folder. |

## Features

**Build a scene**
- Add balls and blocks, choosing their size, mass, elasticity, friction and starting velocity
- Place cannons anywhere along the ground
- Enter velocities and forces as horizontal and vertical parts, or as a size and an angle
- Change an object's properties at any time, and undo or redo the last five actions
- Start from a pre-built projectile motion model

**Run it**
- Play, pause and restart, or slow it down to 1/2, 1/4 or 1/10 speed
- Use the gravity of Earth, the Moon, Mars or Jupiter, or enter your own
- Aim, fire and reload cannons
- Show velocity and force arrows with their values
- Get the same results at any frame rate, because the physics runs at its own fixed time step

**Measure it**
- Plot an object's height, velocity or energy as it moves
- Export the data to a CSV file, with a sample every 0.02 seconds

**Learn from it**
- Answer questions at three levels of difficulty, and see your own statistics
- Teachers can add questions and see students' progress

**Save it**
- Save projects to your account and open them again later
- Try the simulator in guest mode, without an account
