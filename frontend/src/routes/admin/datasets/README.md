# External datasets

The Datasets page uploads CSV and XLSX without showing raw rows. It fetches an aggregate profile, then lets the administrator override suggested classifications and configure identifier actions, free-text redaction, generalization levels, thresholds, and suppression.

The job dialog polls the run endpoint and shows validation and utility metrics after processing. Validated rows enter the existing redaction review and independent approval workflow for CSV or JSON export. Older completed jobs are available without a schema privacy report. Raw purge remains a separate dataset action.

See the [privacy engine guide](../../../../../backend/app/services/anonymization/README.md) for a policy example, limits, and metric definitions. From the frontend directory, run `npm run build` using the installed dependencies.
