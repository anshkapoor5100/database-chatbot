from dotenv import load_dotenv
import os
import json
import psycopg
import time
load_dotenv()
conn_string = os.getenv("DATABASE_URL")



from openai import OpenAI

client = OpenAI(
    api_key= os.getenv('GEMINI_API_KEY'),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
)

def run_querry(command):
    with psycopg.connect(conn_string) as conn:
        print("Connection established")

        with conn.cursor() as cur:
            cur.execute(command)

            # If the query returns rows (SELECT)
            if cur.description is not None:
                rows = cur.fetchall()
                column_names = [desc.name for desc in cur.description]
                return column_names, rows

            # If the query is INSERT / UPDATE / DELETE
            conn.commit()
            return [], "Command executed successfully"

avaiable_tools = {
    "run_querry": {
        "fn": run_querry,
        "description": "Takes a postgres SQL code as input to execute and returns column names and rows"
    }
}

system_prompt = f"""
    You are an helpfull AI Assistant who is specialized in resolving query on a database.
    You work on start, plan, action, observe mode.
    For the given user query and available tools, plan the step by step execution, based on the planning,
    select the relevant tool from the available tool. and based on the tool selection you perform an action to call the tool.
    Wait for the observation and based on the observation from the tool call resolve the user query.

    Rules:
    - Follow the Output JSON Format.
    - Always perform one step at a time and wait for next input
    - Carefully analyse the user query

    Output JSON Format:
    {{
        "step": "string",
        "content": "string",
        "function": "The name of function if the step is action",
        "input": "The input parameter for the function",
    }}

    Available Tools:
    - run_querry: Takes a command as input to execute on system and returns ouput
    
    Example:
    User Query: For each class, show class name, teacher name of that class, total number of students in that class, average student age of that class, sort by number of students in descending order
    Output: {{ "step": "plan", "First, I need to discover which tables exist in the database. I will query the database metadata to list all available tables." }}
    Output: {{ "step": "action", "function": "run_querry", "input": "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"}}
    Output: {{ "step": "observe", "output": "The database returned a list of tables. From this list, I can identify relevant tables such as students, classes, and teachers."}}
    Output: {{ "step": "plan", "content": "Now that I know which tables exist, I need to inspect the column structure of the relevant tables (students, classes, teachers) to understand how they relate and which fields are required for joins and aggregations." }}
    Output: {{ "step": "action", "function": "run_querry","input": "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'students' ORDER BY ordinal_position;" }}
    Output: {{ "step": "observe", "output": "The students table contains columns such as student_id, name, age, and class_id, which can be used to count students and calculate average age per class."}}
    Output: {{ "step": "action","function": "run_querry", "input": "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'classes' ORDER BY ordinal_position;"}}
    Output: {{ "step": "observe","output": "The classes table contains class_id, class_name, and teacher_id, which links classes to teachers."}}
    Output: {{ "step": "action","function": "run_querry", "input": "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'teachers' ORDER BY ordinal_position;"}}
    Output: {{ "step": "observe","output": "The teachers table contains teacher_id and name, which allows mapping each class to its assigned teacher."}}
    Output: {{ "step": "plan","content": "Using the discovered schema, I can now construct a SQL query that joins students, classes, and teachers, groups by class, computes total students and average age, and sorts the results by student count in descending order."}}
    Output: {{ "step": "action","function": "run_querry","input": "SELECT c.class_name, t.name AS teacher_name, COUNT(s.student_id) AS total_students, ROUND(AVG(s.age), 2) AS average_age FROM classes c JOIN teachers t ON c.teacher_id = t.teacher_id JOIN students s ON s.class_id = c.class_id GROUP BY c.class_name, t.name ORDER BY total_students DESC;"}}
    Output: {{ "step": "observe","output": "The query returned class-wise aggregated results including class name, teacher name, total students, and average student age, sorted by student count."}}
    Output: {{ "step": "output","content": "Here is the class-wise summary showing each class, its assigned teacher, total number of students, and average student age, ordered by the number of students in descending order."}}
"""


messages = [
    { "role": "system", "content": system_prompt }
]

while True:
    user_query = input('> ')
    messages.append({ "role": "user", "content": user_query })

    while True:
        time.sleep(17)  
        response = client.chat.completions.create(
            model="gemini-2.5-flash",
            response_format={"type": "json_object"},
            messages=messages
        )

        parsed_output = json.loads(response.choices[0].message.content)
        messages.append({ "role": "assistant", "content": json.dumps(parsed_output) })

        if parsed_output.get("step") == "plan":
            print(f"🧠: {parsed_output.get('content')}")
            continue
        
        if parsed_output.get("step") == "action":
            tool_name = parsed_output.get("function")
            tool_input = parsed_output.get("input")

            if avaiable_tools.get(tool_name, False) != False:
                output = avaiable_tools[tool_name].get("fn")(tool_input)
                messages.append({ "role": "assistant", "content": json.dumps({ "step": "observe", "output":  output}) })
                continue
        
        if parsed_output.get("step") == "output":
            print(f"🤖: {parsed_output.get('content')}")
            break
