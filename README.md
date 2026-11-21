# GO Lakeshore East: Union → Danforth timetable

`timetable.json` lists every Lakeshore East train that boards at Union Station and stops at Danforth, grouped by day. A GitHub Action rebuilds it every night from GO Transit's published GTFS feed and saves it only when the schedule changes.

Times are GO's own: `"d"` is the departure from Union and `"a"` the arrival at Danforth. Times past `24:00` belong to the evening of that day.

To rebuild it by hand:

```
python3 -I build_timetable.py --out timetable.json
```

Timetable data from GO Transit (Metrolinx) open data.
