VISUAL_SPEC_JSON_GUIDE = """
Supported `visual_spec` JSON schemas (use ONLY structured JSON, NEVER image URLs or base64):
1. Bar or Line Chart:
   {"type": "bar_chart", "title": "...", "data": {"categories": ["2020", "2021", "2022"], "unit": "Million", "series": [{"name": "Group A", "values": [12, 18, 25]}]}}
   (or `"type": "line_chart"` with the exact same `data` shape)
2. Pie Chart:
   {"type": "pie_chart", "title": "...", "data": {"labels": ["Sector A", "Sector B", "Sector C"], "values": [45, 35, 20]}}
3. Table:
   {"type": "table", "title": "...", "headers": ["Category", "2020", "2025"], "rows": [["Solar", "15%", "28%"], ["Wind", "10%", "22%"]]}
4. Timeline:
   {"type": "timeline", "title": "...", "data": {"events": [{"date": "1995", "label": "Initial discovery"}, {"date": "2010", "label": "Commercial adoption"}]}}
5. Process Diagram / Map:
   {"type": "process_diagram", "title": "...", "objects": [{"kind": "rect", "x": 40, "y": 120, "w": 180, "h": 70, "label": "Step 1: Collection"}, {"kind": "arrow", "x1": 220, "y1": 155, "x2": 290, "y2": 155}, {"kind": "rect", "x": 290, "y": 120, "w": 180, "h": 70, "label": "Step 2: Filtration"}]}
""".strip()
