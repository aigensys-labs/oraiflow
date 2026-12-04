# ORAIflow v0.7.41

## Policy Monitor automatic loading

- Policy Monitor now fetches its data automatically whenever the workspace is opened, including when it is the initial workspace selected from the URL or saved preferences.
- Policy telemetry loading no longer depends on the global workspace bootstrap request completing successfully.
- Added an explicit initial loading state and refresh-button feedback.
- Filter and pagination changes trigger their own data request.
- Superseded requests cannot overwrite newer filter or page results.

No API, database schema, authorization, dependency range, or dependency-resolution strategy changes are included.
